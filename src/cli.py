"""Run the ARIDIS helpdesk from the command line."""

import argparse
import sqlite3
import sys
import warnings
from getpass import GetPassWarning, getpass
from uuid import UUID, uuid4

from src.approval import ApprovalError, CHECKPOINT_DATABASE, handle_staff_action, submit_proposal, verify_staff
from src.database import DEFAULT_DATABASE, open_database
from src.graph import PHONE_IN_MESSAGE, HelpdeskState, build_graph
from src.llm import ENV_FILE
from src.run_log import DEFAULT_RUNS_DIR, RunLog


class VietnameseHelpFormatter(argparse.HelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        super().add_usage(usage, actions, groups, prefix="Cách dùng: ")


class HelpdeskArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.fail("Tham số không hợp lệ. Dùng --help để xem cách nhập.")

    def fail(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: lỗi: {message}\n")


def handle_ticket(action: str, ticket_id: str, code: str) -> str:
    verify_staff(code, ENV_FILE)
    with open_database(DEFAULT_DATABASE) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS closed_tickets (
            ticket_id TEXT PRIMARY KEY REFERENCES tickets(ticket_id) ON DELETE CASCADE
        ) STRICT""")
        row = db.execute("SELECT issue, c.ticket_id, request_id FROM tickets t LEFT JOIN closed_tickets c "
                         "USING(ticket_id) WHERE t.ticket_id = ?", (ticket_id,)).fetchone()
        if not row:
            raise ApprovalError("Không tìm thấy phiếu hỗ trợ.")
        if action == "dong-phieu":
            db.execute("INSERT OR IGNORE INTO closed_tickets VALUES (?)", (ticket_id,))
        status = "Đã xử lý" if row[1] or action == "dong-phieu" else "Chờ xử lý"
    log = RunLog(str(uuid4()), DEFAULT_RUNS_DIR)
    log.staff_ticket_event("closed" if action == "dong-phieu" else "viewed", row[2])
    return f"{ticket_id} · {status}\nNội dung khách gửi: {row[0]!r}"


def main(argv: list[str] | None = None) -> int:
    parser = HelpdeskArgumentParser(
        description="Trò chuyện với bộ phận hỗ trợ ARIDIS.",
        formatter_class=VietnameseHelpFormatter,
        add_help=False,
    )
    options = parser.add_argument_group("Tùy chọn")
    options.add_argument("-h", "--help", action="help", help="Hiện hướng dẫn rồi thoát.")
    options.add_argument("--customer-id", metavar="MÃ", help="Dùng lại mã khách hàng thử nghiệm từ phiên trước.")
    staff = parser.add_argument_group("Nhân viên")
    staff.add_argument("--staff", choices=("xem", "duyet", "tu-choi", "xem-phieu", "dong-phieu"), help="Xem, duyệt hoặc từ chối yêu cầu đổi trả. Xem hoặc đóng phiếu hỗ trợ.")
    staff.add_argument("--ticket-id", help="Mã phiếu hỗ trợ cần xem hoặc đóng.")
    staff.add_argument("--thread-id", type=UUID, metavar="MÃ_PHIÊN", help="Mã phiên được hiển thị khi yêu cầu chờ duyệt.")
    staff.add_argument("--request-id", type=UUID, metavar="MÃ_YÊU_CẦU", help="Mã yêu cầu được hiển thị khi chờ duyệt.")
    parser.add_argument_group("Tin nhắn").add_argument(
        "message", metavar="TIN_NHẮN", nargs="?", help="Gửi một tin nhắn rồi thoát. Bỏ trống để mở phiên trò chuyện."
    )
    args = parser.parse_args(argv)
    if args.staff:
        ticket_action = args.staff in ("xem-phieu", "dong-phieu")
        if ticket_action:
            if not args.ticket_id or any(x is not None for x in (args.thread_id, args.request_id, args.message, args.customer_id)):
                parser.fail("Thao tác với phiếu chỉ cần --ticket-id.")
        elif args.ticket_id is not None or args.thread_id is None or args.request_id is None or args.message is not None or args.customer_id is not None:
            parser.fail("Chế độ nhân viên cần --thread-id và --request-id.")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", GetPassWarning)
                code = getpass("Mã truy cập nhân viên: ")
            if ticket_action:
                print(handle_ticket(args.staff, args.ticket_id, code))
                return 0
            response = handle_staff_action(
                args.staff, args.thread_id, args.request_id, access_code=code,
                env_file=ENV_FILE, checkpoint_path=CHECKPOINT_DATABASE, runs_dir=DEFAULT_RUNS_DIR,
                database_path=DEFAULT_DATABASE,
            )
        except ApprovalError as error:
            print(error, file=sys.stderr)
            return 1
        except (EOFError, GetPassWarning):
            print("Cần dùng thiết bị đầu cuối hỗ trợ nhập mã truy cập ẩn.", file=sys.stderr)
            return 1
        except KeyboardInterrupt:
            print(file=sys.stderr)
            return 130
        except (OSError, UnicodeError, sqlite3.Error):
            print("Không thể đọc cấu hình nhân viên hoặc truy cập dữ liệu phê duyệt.", file=sys.stderr)
            return 1
        print(response)
        return 0
    if args.ticket_id is not None:
        parser.fail("--ticket-id chỉ dùng trong chế độ nhân viên.")
    if args.thread_id is not None or args.request_id is not None:
        parser.fail("--thread-id và --request-id chỉ dùng trong chế độ nhân viên.")
    if args.message is not None and not args.message.strip():
        parser.fail("Vui lòng nhập nội dung tin nhắn.")

    customer_id = f"demo-{uuid4()}"
    if args.customer_id is not None:
        try:
            token = UUID(args.customer_id.removeprefix("demo-"))
        except ValueError:
            parser.fail("--customer-id phải là mã khách hàng thử nghiệm từ phiên trước.")
        if token.version != 4 or args.customer_id != f"demo-{token}":
            parser.fail("--customer-id phải là mã khách hàng thử nghiệm từ phiên trước.")
        customer_id = args.customer_id

    graph = build_graph()
    thread_id = str(uuid4())

    def respond(message: str) -> int:
        run_id = uuid4()
        state = HelpdeskState(
            customer_id=customer_id,
            thread_id=thread_id,
            run_id=str(run_id),
            message=message,
        )
        show_progress = sys.stdin.isatty() and sys.stderr.isatty()
        if show_progress:
            print("ARIDIS đang xử lý…", end="", file=sys.stderr, flush=True)
        try:
            result = graph.invoke(state, config={"configurable": {"thread_id": thread_id}, "run_id": run_id})
        finally:
            if show_progress:
                print("\r" + " " * 24 + "\r", end="", file=sys.stderr, flush=True)
        proposal = result.get("return_proposal")
        if proposal is not None:
            try:
                response = submit_proposal(proposal, CHECKPOINT_DATABASE, RunLog(str(run_id), DEFAULT_RUNS_DIR))
            except (ApprovalError, OSError, sqlite3.Error):
                print("ARIDIS chưa thể báo trạng thái chờ duyệt. Vui lòng liên hệ bộ phận hỗ trợ.", file=sys.stderr)
                return 1
            print(response)
            return 0
        error_code = result.get("error_code", 0)
        print(result["response"], file=sys.stderr if error_code else sys.stdout)
        return error_code

    if args.message is not None:
        return respond(args.message.strip())

    interactive = sys.stdin.isatty()
    if interactive:
        print(f"Mã khách hàng thử nghiệm: {customer_id}")
    prompt = "Bạn (nhập /exit để thoát)> " if interactive else ""
    try:
        while True:
            message = input(prompt).strip()
            if message == "/exit":
                return 0
            if message.lower() == "/sdt":
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("error", GetPassWarning)
                        message = getpass("Số điện thoại đặt hàng (nhập ẩn): ").strip()
                except GetPassWarning:
                    print("Terminal không hỗ trợ nhập ẩn. Hãy mở Windows Terminal.", file=sys.stderr)
                    continue
                if not PHONE_IN_MESSAGE.fullmatch(message):
                    print("Bạn gõ /sdt rồi chỉ nhập số điện thoại nhé.", file=sys.stderr)
                    continue
            if message:
                respond(message)
    except EOFError:
        return 0
    except KeyboardInterrupt:
        print(file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
