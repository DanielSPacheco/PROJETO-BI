# ui.py
def fmt_int(n):
    try:
        return f"{int(n):,}".replace(",", ".")
    except:
        return "0"

def fmt_money(n):
    try:
        v = float(n or 0)
        s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"R$ {s}"
    except:
        return "R$ 0,00"
