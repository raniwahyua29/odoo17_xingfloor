from odoo import _, api, fields, models

class SgeedeAmazonBucket(models.Model):
    _inherit = 'sgeede.amazon.bucket'

    def _get_object_count_model_and_id(self, res_model, res_id):
        """Return the count of objects for the given res_model and res_id."""
        return self.env['sgeede.amazon.object'].search_count([
            ('res_model', '=', res_model),
            ('res_id', '=', res_id)
        ])
    
    def _rename_model_name(self, res_model, res_id):
        """Return a renamed model name for better readability."""
        model_names = {
            'xf.site.survey': 'Site Survey',
            'sale.order': 'Sales Order',
            'project.task': 'Installation',
        }

        if res_model == 'stock.picking' and res_id:
            res_id = int(res_id)
            stock_picking = self.env['stock.picking'].sudo().browse(res_id)
            if stock_picking:
                if stock_picking.picking_type_code == 'internal':
                    return 'Prepare'
                elif stock_picking.picking_type_code == 'outgoing':
                    return 'Delivery Order'            
        return model_names.get(res_model, res_model)
    
    def _get_file_extension(self, filename):
        """Extract the file extension from the filename."""
        if '.' in filename:
            return filename.split('.')[-1]
        return ''
    
    def _prepare_file_name(self, res_model, res_id, user_id, filename, extra = None):
        """Prepare a default file name based on the res_model, res_id, and user."""
        model_object_count = self._get_object_count_model_and_id(res_model, res_id)
        renamed_model = self._rename_model_name(res_model, res_id)

        if user_id.subcon.code == 'EXTERNAL':
            admin_user_id = int(self.env['ir.config_parameter'].sudo().get_param('xingfloor_custom.xf_installer_admin'))
            
            if not admin_user_id:
                raise UserError('Admin User Not Found')

            user_id = self.env['res.users'].sudo().browse(admin_user_id)

        default_file_name = f"{user_id.name}_{renamed_model}_{model_object_count + 1}.{self._get_file_extension(filename)}"

        if extra:
            return f"{extra}_{default_file_name}"
        
        return default_file_name
        