from personal_finance.books.sheets import workbook_to_sheets
from personal_finance.data import create_holdings
from personal_finance import holdings


def main():
    table = create_holdings(workbook_to_sheets("data/demo_data.xlsx"))
    r = holdings.get_historical_holdings(table)
    r.to_clipboard(excel=True)


if __name__ == "__main__":
    main()
