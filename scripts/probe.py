from playwright.sync_api import sync_playwright
import pandas as pd
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page()
    pg.goto("https://eope-web.dataproject.com/Statistics_AllPlayers.aspx?ID=19", wait_until="networkidle", timeout=90000)
    pg.wait_for_timeout(3000)
    opts = pg.eval_on_selector_all("option", "els => els.map(e=>[e.value, (e.textContent||'').trim()])")
    teamish = [o for o in opts if o[1] and len(o[1]) > 2 and not o[1][0].isdigit()][:25]
    print("OPTIONS:", teamish)
    pg.goto("https://eope-web.dataproject.com/Statistics_AllPlayers.aspx?ID=19&TID=120", wait_until="networkidle", timeout=90000)
    pg.wait_for_timeout(3000)
    try:
        with pg.expect_download(timeout=60000) as di:
            pg.click('input[title="Export to Excel"]')
        di.value.save_as("/tmp/t.xls")
        df = pd.read_excel("/tmp/t.xls", engine="xlrd", header=None)
        print("TID=120 export shape:", df.shape)
    except Exception as e:
        print("TID export ERR:", str(e)[:100])
    b.close()
