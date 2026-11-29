"""Fictional bank files, generated in code, with the importer script for each.

Each builder returns ((file_name, bytes), importer_source).
"""
from io import BytesIO

import openpyxl

HEADER = "import pandas as pd\nfrom pf_import import ImportFile, clean, dates, money\n\n"


def html_statement():
    rows = [
        ("18/08/2026", "Corner Cafe", "", "£4.50", "£1,230.06"),
        ("17/08/2026", "Salary Example Ltd", "£1,234.56", "", "£1,234.56"),
    ]
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    html = (
        "<html><body><table>"
        "<tr><td>Demo Bank statement</td></tr><tr><td>Account 12-34-56 11112222</td></tr>"
        "<tr><td>Date</td><td>Description</td><td>Money in</td><td>Money Out</td>"
        f"<td>Balance</td></tr>{body}</table></body></html>"
    )
    source = HEADER + '''def parse(file: ImportFile) -> pd.DataFrame:
    table = file.html_table(header="Date", encoding="latin-1")
    rows = pd.DataFrame({
        "Date": dates(table["Date"], "%d/%m/%Y"),
        "Description": clean(table["Description"]),
        "Amount": money(table["Money in"]) - money(table["Money Out"]),
        "Balance": money(table["Balance"]),
    })
    return rows.iloc[::-1]
'''
    return ("statement.xls", html.encode("latin-1")), source


def card_xlsx():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Transactions"
    ws.append(["Demo Card"])
    ws.append(["Card ending 0001"])
    for _ in range(4):
        ws.append([])
    ws.append(["Date", "Description", "Amount", "Reference"])
    ws.append(["2026-08-20", "Book Shop", 12.5, "R2"])
    ws.append(["2026-08-19", "Fuel Stop", 40.0, "R1"])
    summary = wb.create_sheet("Summary")
    summary.append(["Total", 52.5])
    out = BytesIO()
    wb.save(out)
    source = HEADER + '''def parse(file: ImportFile) -> pd.DataFrame:
    table = file.excel(sheet="Transactions", header="Date")
    rows = pd.DataFrame({
        "Date": dates(table["Date"], "%Y-%m-%d"),
        "Description": clean(table["Description"]),
        "Amount": -table["Amount"].astype(float),
        "Reference": table["Reference"].astype(str),
    })
    return rows.iloc[::-1]
'''
    return ("card.xlsx", out.getvalue()), source


def multi_account_csv():
    text = (
        "Date,Account,Memo,Amount\n"
        "2026-08-01,Current,Rent\t\t  July,-500.00\n"
        "2026-08-02,Savings,Interest,1.25\n"
        "2026-08-03,Current,Pay,900.00\n"
    )
    source = HEADER + '''def parse(file: ImportFile) -> pd.DataFrame:
    table = file.csv()
    return pd.DataFrame({
        "Date": dates(table["Date"], "%Y-%m-%d"),
        "Account": table["Account"],
        "Description": clean(table["Memo"]),
        "Amount": table["Amount"],
    })
'''
    return ("accounts.csv", text.encode()), source


def products_csv():
    text = (
        "Date,Product,State,Fee,Balance\n"
        "2026-09-01,Everyday,Active,0.00,100.00\n"
        "2026-09-02,Everyday,Active,1.50,98.50\n"
    )
    source = HEADER + '''def parse(file: ImportFile) -> pd.DataFrame:
    table = file.csv()
    table = table[table["State"] == "Active"]
    return pd.DataFrame({
        "Date": dates(table["Date"], "%Y-%m-%d"),
        "Description": table["Product"],
        "Amount": -table["Fee"],
        "Balance": table["Balance"],
    })
'''
    return ("products.csv", text.encode()), source


def broker_csv():
    text = (
        "Action,Time,ID,ISIN,Name,No. of shares,Price,Total\n"
        "Market buy,2026-08-16T11:09:08Z,T1,XS0000000001,Demo Fund,2,10.50,21.00\n"
        "Market sell,2026-08-17T09:00:00Z,T2,XS0000000001,Demo Fund,1,11.00,11.00\n"
    )
    source = HEADER + '''def parse(file: ImportFile) -> pd.DataFrame:
    table = file.csv()
    kind = table["Action"].map({"Market buy": "Buy", "Market sell": "Sell"})
    return pd.DataFrame({
        "Date": dates(table["Time"], "ISO8601").dt.tz_localize(None),
        "Type": kind,
        "ISIN": table["ISIN"],
        "Name": table["Name"],
        "Shares": table["No. of shares"],
        "Price": table["Price"],
        "Amount": table["Total"],
        "Reference": table["ID"],
    })
'''
    return ("broker.csv", text.encode()), source
