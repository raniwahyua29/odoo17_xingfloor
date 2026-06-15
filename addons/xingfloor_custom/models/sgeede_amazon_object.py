from odoo import _, api, fields, models
from odoo.exceptions import UserError
from boto3.s3.transfer import S3UploadFailedError
from botocore.exceptions import ClientError

class SgeedeAmazonObject(models.Model):
    _inherit = 'sgeede.amazon.object'

    def _prepare_amazon_s3_object(self):
        res = super()._prepare_amazon_s3_object()
        res['object_model_name'] = self.bucket_id._rename_model_name(self.res_model, self.res_id)

        if self.res_model == 'stock.picking' and self.res_id:
            stock_picking = self.env['stock.picking'].sudo().browse(self.res_id)
            if stock_picking:
                if stock_picking.picking_type_code == 'internal':
                    res['object_model_name'] = 'Prepare'
                elif stock_picking.picking_type_code == 'outgoing':
                    res['object_model_name'] = 'Delivery Order'
        
        return res
    
    def unlink(self):
        """Override unlink to delete objects from S3."""
        for obj in self:
            # Determine related sale.order records based on the object's res_model/res_id
            sale_orders = self.env['sale.order'].browse()
            try:
                if obj.res_model == 'xf.site.survey' and obj.res_id:
                    survey = self.env['xf.site.survey'].sudo().browse(obj.res_id)
                    if survey and survey.sale_id:
                        sale_orders |= survey.sale_id

                elif obj.res_model == 'stock.picking' and obj.res_id:
                    picking = self.env['stock.picking'].sudo().browse(obj.res_id)
                    if picking and picking.sale_id:
                        sale_orders |= picking.sale_id

                elif obj.res_model == 'project.task' and obj.res_id:
                    task = self.env['project.task'].sudo().browse(obj.res_id)
                    if task and task.sale_order_id:
                        sale_orders |= task.sale_order_id
                    # Also include sale orders linked via pickings for this sale order
                    if task and task.sale_order_id:
                        pickings = self.env['stock.picking'].sudo().search([('sale_id', '=', task.sale_order_id.id)])
                        for p in pickings:
                            if p.sale_id:
                                sale_orders |= p.sale_id

                elif obj.res_model == 'sale.order' and obj.res_id:
                    sale = self.env['sale.order'].sudo().browse(obj.res_id)
                    if sale:
                        sale_orders |= sale

                # Delete object from S3
                obj.bucket_id.delete_object(obj.object_name)

                # Post a message to related sale orders about the deletion
                if sale_orders:
                    # Prepare a readable description using available helpers
                    try:
                        object_label = obj._prepare_amazon_s3_object().get('name') or obj.object_name
                    except Exception:
                        object_label = obj.object_name

                    message = _("File '%s' (%s) was removed from S3 by %s.") % (
                        object_label,
                        obj.bucket_id._rename_model_name(obj.res_model, obj.res_id),
                        (self.env.user.name or 'System'),
                    )
                    for sale in sale_orders:
                        try:
                            sale.sudo().message_post(body=message)
                        except Exception:
                            # Don't prevent unlink if messaging fails; continue
                            pass

            except (S3UploadFailedError, ClientError) as e:
                raise UserError(_("Failed to delete object from S3: %s") % e)

        return super(SgeedeAmazonObject, self).unlink()
            


        
