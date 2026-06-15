env.cr.execute("SELECT id, is_downpayment, price_unit FROM sale_order_line ORDER BY id DESC LIMIT 5")
print(env.cr.fetchall())
