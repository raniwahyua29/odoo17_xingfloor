python3 /opt/odoo/odoo-bin shell -c /etc/odoo.conf -d xingfloor << 'PYTHON_EOF'
product = env['product.product'].search([('name', 'ilike', 'GLASS NEW')], limit=1)
if product:
    print(f"Product: {product.name}")
    print(f"detailed_type: {product.detailed_type}")
    print(f"qty_available: {product.qty_available}")
    print(f"free_qty: {product.free_qty}")
    print(f"virtual_available: {product.virtual_available}")
    
    # Check SO lines
    lines = env['sale.order.line'].search([('product_id', '=', product.id)])
    for l in lines:
        print(f"SO: {l.order_id.name}, Line qty: {l.product_uom_qty}, free_qty_today: {l.free_qty_today}, xf_effective_qty: {l.xf_effective_qty}")
else:
    print("Product not found")
PYTHON_EOF
