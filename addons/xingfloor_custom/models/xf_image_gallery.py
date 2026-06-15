from odoo import api, fields, models, tools, _

class XfImageGallery(models.Model):
    _name = 'xf.image.gallery'
    _description = 'Image Gallery'

    name = fields.Char('Name')
    image = fields.Binary('Image')
    site_survey_id = fields.Many2one('xf.site.survey', 'Site Survey')
    sale_order_id = fields.Many2one('sale.order', 'Sale Order')

    def default_get(self, fields):
        res = super(XfImageGallery, self).default_get(fields)
        res['name'] = f"Image {self.id}"
        return res
    
    def create(self, vals):
        vals_list = vals if isinstance(vals, list) else [vals]
        for val in vals_list:
            if val.get('sale_order_id'):
                sale_order = self.env['sale.order'].browse(val.get('sale_order_id'))
                if sale_order.survey_id:
                    val['site_survey_id'] = sale_order.survey_id.id
            elif val.get('site_survey_id'):
                site_survey = self.env['xf.site.survey'].browse(val.get('site_survey_id'))
                if site_survey.sale_id:
                    val['sale_order_id'] = site_survey.sale_id.id
                
        return super(XfImageGallery, self).create(vals)