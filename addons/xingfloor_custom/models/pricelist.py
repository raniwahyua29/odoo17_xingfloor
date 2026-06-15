from odoo import api, fields, models

class ProductPricelistItem(models.Model):
	_inherit = 'product.pricelist.item'
	_order = "applied_on, min_quantity desc, categ_id desc, sequence, id desc"

	supply_type_id = fields.Many2one('xf.supply.type', 'Supply Type')
	supply_type = fields.Selection(string='Supply Type Selection', related="supply_type_id.supply_type")
	installation_type_id = fields.Many2one('xf.installation.type', 'Installation Type')
	sqft_price = fields.Float('Sqft Price')
	fixed_price = fields.Float(string="Fixed Price", digits='Product Price', copy=True, compute="_compute_fixed_price", store=True)
	uom_id = fields.Many2one('uom.uom', 'UoM', related="product_tmpl_id.uom_id")
	sequence = fields.Integer('Sequence', default=10)
	price_unit = fields.Float('Price Unit', compute="_compute_price_unit", store=True)
	labour_fee = fields.Float('Labour Fee', compute="_compute_labour_and_trip_fee", store=True)
	trip_fee = fields.Float('Trip Fee', compute="_compute_labour_and_trip_fee", store=True)

	@api.onchange('product_tmpl_id')
	def onchange_product_tmpl_id(self):
		for item in self:
			if item.product_tmpl_id:
				product_id = self.env['product.product'].search([('product_tmpl_id','=',item.product_tmpl_id.id)], limit=1)
				item.product_id = product_id
				item.company_id = self.env.company
			else:
				item.company_id = False

	@api.depends('product_tmpl_id','product_tmpl_id.list_price')
	def _compute_price_unit(self):
		for item in self:
			if item.product_tmpl_id and item.product_tmpl_id.list_price > 0:
				item.price_unit = item.product_tmpl_id.list_price
			else:
				item.price_unit = 0


	# @api.depends('labour_fee','trip_fee','price_unit')
	# def _compute_fixed_price(self):
	# 	for record in self:
	# 		price = 0
	# 		if record.supply_type_id and record.installation_type_id:
	# 			price = record.price_unit + record.trip_fee + record.labour_fee
	# 		elif record.supply_type_id and not record.installation_type_id:
	# 			price = record.price_unit + record.trip_fee
	# 		else:
	# 			price = 0

	# 		record.fixed_price = price

	@api.depends('sqft_price','uom_id')
	def _compute_fixed_price(self):
		for record in self:
			old_sales_price = record.fixed_price
			if record.sqft_price and record.uom_id:
				sqft_uom = self.env['uom.uom'].search([('category_id','=',record.uom_id.category_id.id),('is_sqft','=',True)])
				if sqft_uom and not record.uom_id.is_sqft:
					ratio = sqft_uom.ratio
					fully_ratio = sqft_uom.ratio * record.uom_id.ratio
					sqft_price = record.sqft_price
					sales_price = sqft_price * fully_ratio
					record.fixed_price = sales_price
				elif sqft_uom and record.uom_id.is_sqft:
					sales_price = record.sqft_price * 1
					record.fixed_price = sales_price
				else:
					record.fixed_price = old_sales_price
			else:
				record.fixed_price = old_sales_price


	@api.depends('supply_type_id','installation_type_id','product_tmpl_id.categ_id','product_tmpl_id.categ_id.labour_fee','product_tmpl_id.categ_id.trip_fee')
	def _compute_labour_and_trip_fee(self):
		for itm in self:
			if itm.product_tmpl_id.categ_id.labour_fee > 0:
				for item in itm.product_tmpl_id.pricelist_item_ids:
					if item.supply_type_id and item.installation_type_id:
						item.labour_fee = itm.product_tmpl_id.categ_id.labour_fee
						item.trip_fee = itm.product_tmpl_id.categ_id.trip_fee
					else:
						item.labour_fee = 0
			else:
				itm.labour_fee = 0

			if itm.product_tmpl_id.categ_id.trip_fee > 0:
				for item in itm.product_tmpl_id.pricelist_item_ids:
					if item.supply_type_id and not item.installation_type_id:
						item.trip_fee = itm.product_tmpl_id.categ_id.trip_fee

			else:
				itm.trip_fee = 0

	def reassign_trip_and_labour(self):
		products = self.env['product.template'].search([])
		for product in self:
			if product.categ_id.labour_fee > 0:
				supply_install_items = product.pricelist_item_ids.filtered(lambda x: x.supply_type_id and x.installation_type_id)
				for item in supply_install_items:
					item.write({'labour_fee': product.categ_id.labour_fee})
			else:
				for item in product.pricelist_item_ids:
					item.write({'labour_fee': 0})

			if product.categ_id.trip_fee > 0:
				supply_install_items = product.pricelist_item_ids.filtered(lambda x: x.supply_type_id and not x.installation_type_id)
				for item in supply_install_items:
					item.write({'trip_fee': product.categ_id.trip_fee})
			else:
				for item in product.pricelist_item_ids:
					item.write({'trip_fee': 0})


