$py = ".\.venv\Scripts\python.exe"
$phien = ".local/hd048/$([guid]::NewGuid())"
New-Item -ItemType Directory -Path $phien | Out-Null
$setup = @'
import sys
from pathlib import Path
from datetime import timedelta
from data.seed import seed_database
from src.database import open_database
from src.returns import today_in_vietnam
db = Path(sys.argv[1]) / 'helpdesk.sqlite'
if not seed_database(db):
    raise FileExistsError(db)
today = today_in_vietnam()
with open_database(db) as conn:
    conn.execute("UPDATE customers SET phone='+84823101791' WHERE customer_id='CUST-001'")
    conn.execute("UPDATE orders SET ordered_on=?, delivered_on=? WHERE order_number='ORD-0001'",
                 ((today - timedelta(days=3)).isoformat(), (today - timedelta(days=1)).isoformat()))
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
function Approve-Aridis { Start-Aridis --staff duyet --thread-id $maPhien --request-id $maYeuCau }
