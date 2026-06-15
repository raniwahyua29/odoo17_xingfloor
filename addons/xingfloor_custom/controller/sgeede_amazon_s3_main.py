from odoo import http, _
from odoo.http import request
from odoo.addons.sgeede_amazon_s3_integration.controllers.main import SgeedeAmazonS3Controller
import json

class SgeedeAmazonS3MainController(SgeedeAmazonS3Controller):
    def _get_linked_objects(self, res_model, res_id):
        linked_objects = request.env['sgeede.amazon.object']

        if res_model == 'xf.site.survey':
            xf_site_survey_id = request.env['xf.site.survey'].sudo().browse(res_id)

            if not xf_site_survey_id.sale_id:
                return linked_objects

            linked_objects = request.env['sgeede.amazon.object'].sudo().get_all_objects_by_model_and_id('sale.order', xf_site_survey_id.sale_id.id, isDict=False)

        elif res_model == 'stock.picking':
            stock_picking_id = request.env['stock.picking'].sudo().browse(res_id)

            if not stock_picking_id.sale_id:
                return linked_objects

            linked_objects = request.env['sgeede.amazon.object'].sudo().get_all_objects_by_model_and_id('sale.order', stock_picking_id.sale_id.id, isDict=False)

            if stock_picking_id.sale_id and stock_picking_id.sale_id.survey_id:
                linked_objects += request.env['sgeede.amazon.object'].sudo().get_all_objects_by_model_and_id('xf.site.survey', stock_picking_id.sale_id.survey_id.id, isDict=False)

        elif res_model == 'project.task':
            project_task_id = request.env['project.task'].sudo().browse(res_id)

            if not project_task_id.sale_order_id:
                return linked_objects

            # File dari Sale Order
            linked_objects = request.env['sgeede.amazon.object'].sudo().get_all_objects_by_model_and_id(
                'sale.order', project_task_id.sale_order_id.id, isDict=False
            )

            # File dari Survey
            if project_task_id.sale_order_id.survey_id:
                linked_objects += request.env['sgeede.amazon.object'].sudo().get_all_objects_by_model_and_id(
                    'xf.site.survey', project_task_id.sale_order_id.survey_id.id, isDict=False
                )

            # File dari Delivery Orders (DO / stock.picking)
            stock_pickings = request.env['stock.picking'].sudo().search([
                ('sale_id', '=', project_task_id.sale_order_id.id)
            ])
            for picking in stock_pickings:
                linked_objects += request.env['sgeede.amazon.object'].sudo().get_all_objects_by_model_and_id(
                    'stock.picking', picking.id, isDict=False
                )

        elif res_model == 'sale.order':
            sale_order_id = request.env['sale.order'].sudo().browse(res_id)

            if not sale_order_id:
                return linked_objects

            if sale_order_id.survey_id:
                linked_objects = request.env['sgeede.amazon.object'].sudo().get_all_objects_by_model_and_id('xf.site.survey', sale_order_id.survey_id.id, isDict=False)
            
        return linked_objects
            
    @http.route('/sgeede_amazon_s3/get_objects', type='json', auth='user', methods=['POST'], csrf=False)
    def get_objects(self, **kwargs):
        data = json.loads(request.httprequest.data)
        res_model = data.get("res_model")
        res_id = data.get("res_id")

        try:
            result = []
            objects = request.env['sgeede.amazon.object'].sudo().get_all_objects_by_model_and_id(res_model, res_id, isDict=False)
            
            for obj in objects:
                obj_data = obj._prepare_amazon_s3_object()
                obj_data['readonly'] = False
                result.append(obj_data)
            
            linked_objects = self._get_linked_objects(res_model, res_id)
            
            if not linked_objects:
                return result
            
            for linked_object in linked_objects:
                linked_object_data = linked_object._prepare_amazon_s3_object()
                linked_object_data['readonly'] = False
                result.append(linked_object_data)

            return result
        except Exception as e:
            return {'error': str(e)}
        
    @http.route('/sgeede_amazon_s3/create_object', type='json', auth='user', methods=['POST'], csrf=False)
    def create_object(self, **kwargs):
        data = json.loads(request.httprequest.data)
        filename = data.get("filename")
        mimetype = data.get("mimetype")
        res_model = data.get("res_model")
        res_id = data.get("res_id")
        object_name = data.get("object_name")
        file_size = data.get("file_size")
        user = request.env.user
        
        bucket_id = request.env['ir.config_parameter'].sudo().get_param('sgeede_amazon_s3_integration.sgeede_amazon_s3_bucket_id')

        if not bucket_id:
            return {"error": "No S3 bucket configured."}
        
        bucket_id = int(bucket_id)
        bucket_id = request.env['sgeede.amazon.bucket'].sudo().browse(bucket_id)
        prepared_file_name = bucket_id._prepare_file_name(res_model, res_id, user, filename)

        try:
            if not all([filename, mimetype, res_model, res_id, object_name, bucket_id]):
                return {"error": "Missing required parameters."}
            
            obj = request.env['sgeede.amazon.object'].with_user(user).create({
                'name': prepared_file_name,
                'mime_type': mimetype,
                'res_model': res_model,
                'res_id': res_id,
                'object_name': object_name,
                'file_size': file_size,
                'bucket_id': bucket_id.id,
            })
            return {"result": {"id": obj.id}}
        except Exception as e:
            return {"error": str(e)}