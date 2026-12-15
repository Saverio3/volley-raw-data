from playwright.sync_api import sync_playwright
import pandas as pd
url = "https://eope-web.dataproject.com/Statistics_AllPlayers.aspx?ID=19"
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page()
    pg.goto(url, wait_until="networkidle", timeout=90000)
    pg.wait_for_timeout(4000)
    try:
        with pg.expect_download(timeout=90000) as di:
            pg.click('input[title="Export to Excel"]')
        path = di.value.path()
        df = pd.read_excel(path, engine="xlrd", header=None)
        print("DOWNLOADED shape:", df.shape)
        found = df.apply(lambda r: r.astype(str).str.contains("VASILEVA", case=False).any(), axis=1).any()
        print("Elitsa present:", bool(found))
    except Exception as e:
        print("ERR:", str(e)[:150])
    b.close()
