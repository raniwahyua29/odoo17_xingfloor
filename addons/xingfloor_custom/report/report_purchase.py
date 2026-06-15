from odoo import api, models

class ReportPurchaseOrderCustom(models.AbstractModel):
    _name = 'report.xingfloor_custom.report_purchase_order_document'
    _description = 'Custom Purchase Order Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['purchase.order'].browse(docids)
        company = self.env.company
        return {
            'doc_ids': docids,
            'doc_model': 'purchase.order',
            'docs': docs,
            'company': company,
        }
