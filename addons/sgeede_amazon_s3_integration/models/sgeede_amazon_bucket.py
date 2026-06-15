from odoo import _, api, fields, models
from odoo.exceptions import UserError
from boto3.s3.transfer import S3UploadFailedError
from botocore.exceptions import ClientError
import uuid

import boto3

class SgeedeAmazonBucket(models.Model):
    _name = 'sgeede.amazon.bucket'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Amazon S3 Bucket'

    name = fields.Char(string='Bucket Name', required=True, tracking=True)
    region = fields.Char(string='Region', required=True, tracking=True)
    total_object_size = fields.Float(string='Total Object Size (MB)', compute='_compute_total_object_size')
    
    def _get_bucket_not_found_error_message(self):
        """Return an error message if the bucket doesn't exist."""
        return _("Bucket '%s' doesn't exist, Please fill name with an existing bucket.") % self.name

    def _prepare_s3_client_credentials(self):
        """Prepare Amazon S3 credentials."""
        amazon_s3_client_access_key = self.env['ir.config_parameter'].sudo().get_param('sgeede_amazon_s3_integration.sgeede_amazon_s3_access_key')
        amazon_s3_client_secret_key = self.env['ir.config_parameter'].sudo().get_param('sgeede_amazon_s3_integration.sgeede_amazon_s3_secret_key')
        amazon_s3_client_region = self.env['ir.config_parameter'].sudo().get_param('sgeede_amazon_s3_integration.sgeede_amazon_s3_region')

        if not all([amazon_s3_client_access_key, amazon_s3_client_secret_key, amazon_s3_client_region]):
            raise UserError(_("Please configure your AWS credentials in the settings."))

        return {
            'amazon_s3_client_access_key': amazon_s3_client_access_key,
            'amazon_s3_client_secret_key': amazon_s3_client_secret_key,
            'amazon_s3_client_region': amazon_s3_client_region
        }

    def get_s3_client(self):
        """Create and return an S3 client using boto3."""
        try:
            credentials = self._prepare_s3_client_credentials()
            amazon_s3_client_access_key = credentials['amazon_s3_client_access_key']
            amazon_s3_client_secret_key = credentials['amazon_s3_client_secret_key']
            amazon_s3_client_region = credentials['amazon_s3_client_region']

            return boto3.client(
                's3',
                aws_access_key_id=amazon_s3_client_access_key,
                aws_secret_access_key =amazon_s3_client_secret_key,
                region_name=amazon_s3_client_region
            )
        except ClientError as e:
            raise UserError(_("Failed to create S3 client: %s") % e)
        
    def upload_file(self, file_path, object_name):
        """Upload a file to the S3 bucket and return a browser-accessible URL."""
        s3_client = self.get_s3_client()
        try:
            s3_client.upload_file(file_path, self.name, object_name)
            # Generate a public URL (assuming the object is public or bucket policy allows access)
            region = self.region or self._prepare_s3_client_credentials()['amazon_s3_client_region']
            # Use virtual-hosted–style URL for modern S3
            url = f"https://{self.name}.s3.{region}.amazonaws.com/{object_name}"
            return url
        except S3UploadFailedError as e:
            raise UserError(_("File upload failed: %s") % e)
        except ClientError as e:
            raise UserError(_("Failed to upload file: %s") % e)
        
    def get_presigned_expiration(self):
        """Get expiration for presigned URLs from config, default 3600, max 604800."""
        param = self.env['ir.config_parameter'].sudo().get_param('sgeede_amazon_s3_integration.presigned_expiration')

        if not param:
            raise UserError(_("Presigned URL expiration parameter is not set."))
        elif int(param) > 604800:
            raise UserError(_("Presigned URL expiration cannot exceed 604800 seconds (7 days)."))

        # Ensure the expiration is an integer, default to 3600 if not set
        try:
            exp = int(param or 3600)
        except Exception:
            exp = 3600
            
        return min(max(exp, 1), 604800)

    def generate_presigned_post(self, object_name, expiration=3600):
        """Generate a presigned POST for uploading to S3."""
        s3_client = self.get_s3_client()
        try:
            response = s3_client.generate_presigned_post(
                Bucket=self.name,
                Key=object_name,
                ExpiresIn=expiration,
                Fields={},
            )

            return response
        except ClientError as e:
            raise UserError(_("Failed to generate presigned POST: %s") % e)
        
    def _prepare_object_name(self, filename, res_model, res_id):
        """Prepare the object name for S3."""

        environment = self.env['ir.config_parameter'].sudo().get_param('sgeede_amazon_s3_integration.sgeede_amazon_s3_environment')
        unique_key = self.env['ir.config_parameter'].sudo().get_param('sgeede_amazon_s3_integration.sgeede_amazon_s3_unique_key')

        if not environment:
            raise UserError(_("Failed to prepare object name, please set Amazon S3 environment."))
        if not unique_key:
            raise UserError(_("Failed to prepare object name, please generate a unique key."))

        return f"{environment}/{unique_key}/{res_model}/{res_id}/{uuid.uuid4()}/{filename}"
            
    def _generate_presigned_post(self, filename, mimetype, res_model, res_id):
        """Generate a presigned URL for uploading to S3."""
        object_name = self._prepare_object_name(filename, res_model, res_id)
        expiration = self.get_presigned_expiration()
        try:
            presigned_post = self.generate_presigned_post(object_name, expiration=expiration)
            return {
                "url": presigned_post['url'],
                "fields": presigned_post['fields'],
                "object_name": object_name,
                "mimetype": mimetype
            }
        except UserError as e:
            return {"error": str(e)}
        
    def delete_object(self, object_name):
        """Delete an object from the S3 bucket."""
        s3_client = self.get_s3_client()
        try:
            s3_client.delete_object(Bucket=self.name, Key=object_name)
        except ClientError as e:
            raise UserError(_("Failed to delete object: %s") % e)
        
    def list_objects(self):
        """List objects in the S3 bucket."""
        s3_client = self.get_s3_client()
        try:
            response = s3_client.list_objects_v2(Bucket=self.name)
            if 'Contents' in response:
                return [obj['Key'] for obj in response['Contents']]
            else:
                return []
        except ClientError as e:
            raise UserError(_("Failed to list objects: %s") % e)
        
    def get_bucket_location(self):
        """Get the location of the S3 bucket."""
        s3_client = self.get_s3_client()
        try:
            response = s3_client.get_bucket_location(Bucket=self.name)
            return response['LocationConstraint']
        except ClientError as e:
            raise UserError(_("Failed to get bucket location: %s") % e)
        
    def check_bucket_exists(self, bucket_name):
        """Check if the S3 bucket exists."""
        s3_client = self.get_s3_client()
        try:
            s3_client.head_bucket(Bucket=bucket_name)
            return True
        except ClientError as e:
            if e.response['Error']['Code'] == '404':
                return False
            else:
                raise UserError(_("Failed to check bucket existence: %s") % e)
        
    @api.model_create_multi
    def create(self, vals_list):
        res = super(SgeedeAmazonBucket, self).create(vals_list)

        # Check if the bucket already exists
        for bucket in res:
            if not bucket.check_bucket_exists(bucket.name):
                raise UserError(bucket._get_bucket_not_found_error_message())

        return res
    
    def write(self, vals):
        """Override write to ensure bucket name uniqueness."""
        if 'name' in vals:
            for bucket in self:
                if not bucket.check_bucket_exists(vals['name']):
                    raise UserError(bucket._get_bucket_not_found_error_message())
            
        return super(SgeedeAmazonBucket, self).write(vals)
    
    def _compute_total_object_size(self):
        """Compute the total size of all objects in the bucket."""
        for bucket in self:
            total_size = 0.0
            try:
                s3_client = bucket.get_s3_client()
                response = s3_client.list_objects_v2(Bucket=bucket.name)
                if 'Contents' in response:
                    total_size = sum(obj['Size'] for obj in response['Contents']) / (1024 * 1024)  # Convert to MB
            except ClientError as e:
                raise UserError(_("Failed to compute total object size: %s") % e)
            bucket.total_object_size = total_size

    def action_test_bucket_connection_by_name(self):
        """Test the connection to the S3 bucket by its name."""
        bucket_name = self.name
        if not bucket_name:
            raise UserError(_("Bucket name is required to test the connection."))

        try:
            s3_client = self.get_s3_client()
            s3_client.head_bucket(Bucket=bucket_name)
            # Show notification on success
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Success'),
                    'message': _("Connection to bucket '%s' is successful.") % bucket_name,
                    'type': 'success',
                    'sticky': False,
                }
            }
        except ClientError as e:
            raise UserError(_("Failed to connect to bucket '%s': %s") % (bucket_name, e))