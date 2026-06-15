import xmlrpc.client

url = 'http://localhost:8069'
db = 'odoo'
username = 'admin'
password = 'a'

common = xmlrpc.client.ServerProxy('{}/xmlrpc/2/common'.format(url))
uid = common.authenticate(db, username, password, {})
models = xmlrpc.client.ServerProxy('{}/xmlrpc/2/object'.format(url))

reservations = models.execute_kw(db, uid, password, 'xf.soft.reservation', 'search_read', [[]], {'fields': ['name', 'sequence', 'order_id', 'sale_line_id'], 'limit': 5})
print(reservations)
