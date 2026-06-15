from odoo import http
from odoo.http import request
import werkzeug
import json


class SgeedeAmazonS3Controller(http.Controller):
    @http.route('/sgeede_amazon_s3/generate_presigned_post', type='json', auth='user', methods=['POST'], csrf=False)
    def generate_presigned_post(self, **kwargs):
        """Generate a presigned URL for uploading to S3."""
        data = json.loads(request.httprequest.data)
        filename = data.get("filename")
        mimetype = data.get("mimetype")
        res_model = data.get("res_model")
        res_id = data.get("res_id")

        try:
            if not filename or not mimetype or not res_model or not res_id:
                return {"error": "Missing required parameters."}
            
            # Get bucket from config
            bucket_id = request.env['ir.config_parameter'].sudo().get_param('sgeede_amazon_s3_integration.sgeede_amazon_s3_bucket_id')
            if not bucket_id:
                return {"error": "No S3 bucket configured."}
            bucket = request.env['sgeede.amazon.bucket'].sudo().browse(int(bucket_id))

            if not bucket.exists():
                return {"error": "Configured S3 bucket does not exist."}
            
            return bucket._generate_presigned_post(filename, mimetype, res_model, res_id)
        except Exception as e:
            return {"error": str(e)}
    
    @http.route('/sgeede_amazon_s3/get_objects', type='json', auth='user', methods=['POST'], csrf=False)
    def get_objects(self, **kwargs):
        data = json.loads(request.httprequest.data)
        res_model = data.get("res_model")
        res_id = data.get("res_id")

        try:
            objects = request.env['sgeede.amazon.object'].sudo().get_all_objects_by_model_and_id(res_model, res_id)
            return objects  # Return the array directly, not wrapped in result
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
        
        bucket_id = request.env['ir.config_parameter'].sudo().get_param('sgeede_amazon_s3_integration.sgeede_amazon_s3_bucket_id')

        if not bucket_id:
            return {"error": "No S3 bucket configured."}
        
        bucket_id = int(bucket_id)

        try:
            if not all([filename, mimetype, res_model, res_id, object_name, bucket_id]):
                return {"error": "Missing required parameters."}
            
            obj = request.env['sgeede.amazon.object'].sudo().create({
                'name': filename,
                'mime_type': mimetype,
                'res_model': res_model,
                'res_id': res_id,
                'object_name': object_name,
                'file_size': file_size,
                'bucket_id': bucket_id,
            })
            return {"result": {"id": obj.id}}
        except Exception as e:
            return {"error": str(e)}
    
    @http.route('/sgeede_amazon_s3/delete_object', type='json', auth='user', methods=['POST'], csrf=False)
    def delete_object(self, **kwargs):
        data = json.loads(request.httprequest.data)
        object_id = data.get("object_id")
        object_name = data.get("object_name")
        try:
            if object_id:
                obj = request.env['sgeede.amazon.object'].sudo().browse(object_id)
                if not obj.exists():
                    return {"error": "Object not found."}
                # Delete from S3
                obj.bucket_id.delete_object(obj.object_name)
                # Delete record
                obj.unlink()
            elif object_name:
                # Find bucket from config
                bucket_id = request.env['ir.config_parameter'].sudo().get_param('sgeede_amazon_s3_integration.sgeede_amazon_s3_bucket_id')
                if not bucket_id:
                    return {"error": "No S3 bucket configured."}
                bucket = request.env['sgeede.amazon.bucket'].sudo().browse(int(bucket_id))
                bucket.delete_object(object_name)
            else:
                return {"error": "Missing object_id or object_name."}
            return {"result": "ok"}
        except Exception as e:
            return {"error": str(e)}