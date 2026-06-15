from odoo import models, fields, api

class ResourceResource(models.Model):
    _inherit = 'resource.resource'

    sequence = fields.Integer(string='Sequence', default=0, index=True)
    
    @api.model
    def reorder_resources_by_ids(self, ordered_ids):
        """Terima list ID dan tulis sequence 10, 20, 30..."""
        print(f"🔵 REORDER DIPANGGIL dengan IDs: {ordered_ids}")
        
        if not ordered_ids:
            print("⚠️ List kosong, abort")
            return False
        
        for index, res_id in enumerate(ordered_ids):
            resource = self.browse(res_id)
            if not resource.exists():
                print(f"⚠️ Resource ID {res_id} tidak ditemukan")
                continue
            
            new_seq = index * 10
            resource.sudo().write({'sequence': new_seq})
            print(f"✅ ID {res_id} ({resource.name}) → sequence = {new_seq}")
        
        return True