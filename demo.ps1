$py = ".\.venv\Scripts\python.exe"
$phien = ".local/hd048/$([guid]::NewGuid())"
New-Item -ItemType Directory -Path $phien | Out-Null
$setup = @'
import sys
from pathlib import Path
from data.seed import seed_database
db = Path(sys.argv[1]) / 'helpdesk.sqlite'
if not seed_database(db):
    raise FileExistsError(db)
'@
$setup | & $py -X utf8 - $phien
if ($LASTEXITCODE) { throw 'Không tạo được đơn mẫu.' }
$cli = @'
import sys
from functools import partial
from pathlib import Path
from src import cli
folder = Path(sys.argv.pop(1)).resolve()
cli.DEFAULT_DATABASE = folder / 'helpdesk.sqlite'
cli.CHECKPOINT_DATABASE = folder / 'approval.sqlite'
cli.DEFAULT_RUNS_DIR = folder / 'runs'
cli.build_graph = partial(cli.build_graph, database_path=cli.DEFAULT_DATABASE, runs_dir=cli.DEFAULT_RUNS_DIR)
pending = folder / 'pending.ids'
if sys.argv[1:] == ['--demo-approve']:
    ids = pending.read_text(encoding='ascii').split() if pending.exists() else []
    if len(ids) != 2:
        sys.exit('Phiên demo này chưa có yêu cầu chờ duyệt.')
    result = cli.main(['--staff', 'duyet', '--thread-id', ids[0], '--request-id', ids[1]])
    if result == 0:
        pending.write_text('', encoding='ascii')
    sys.exit(result)

if '--staff' not in sys.argv:
    pending.write_text('', encoding='ascii')
    submit = cli.submit_proposal

    def save_proposal(proposal, checkpoint, log):
        pending.write_text('', encoding='ascii')
        response = submit(proposal, checkpoint, log)
        pending.write_text(f'{proposal.thread_id} {proposal.request_id}', encoding='ascii')
        return response

    cli.submit_proposal = save_proposal
sys.exit(cli.main())
'@
function Show-AridisData {
    Write-Host "ARIDIS · Trợ lý cửa hàng giày"
    Write-Host "Đơn hàng, khách hàng và tồn kho · $phien/helpdesk.sqlite"
    Write-Host "Chính sách và câu hỏi thường gặp · data/policies/"
    $counts = & $py -X utf8 -c "import sqlite3,sys; db=sqlite3.connect(sys.argv[1]); print(*db.execute('SELECT (SELECT COUNT(*) FROM customers), (SELECT COUNT(*) FROM orders), (SELECT COUNT(*) FROM products)').fetchone())" "$phien/helpdesk.sqlite"
    $customers, $orders, $products = $counts.Split(' ')
    Write-Host "$customers khách · $orders đơn hàng · $products mẫu giày"
}
function Start-Aridis { & $py -X utf8 -c $cli $phien @args }
function Show-Aridis {
    & $py -X utf8 -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('SELECT COUNT(*), COALESCE(SUM(amount_vnd),0) FROM transactions').fetchone())" "$phien/helpdesk.sqlite"
}
function Approve-Aridis { Start-Aridis --demo-approve }
