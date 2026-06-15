from odoo import _, api, fields, models
from odoo.exceptions import UserError
from boto3.s3.transfer import S3UploadFailedError
from botocore.exceptions import ClientError

import pytz

class SgeedeAmazonObject(models.Model):
    _name = 'sgeede.amazon.object'
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = 'Uploaded files to Amazon S3 storage'

    name = fields.Char(string='File Name', required=True, tracking=True)
    bucket_id = fields.Many2one('sgeede.amazon.bucket', string='Bucket ID', required=True, tracking=True)
    mime_type = fields.Char(string='MIME Type', required=True, tracking=True)
    res_model = fields.Char(string='Resource Model', required=True, tracking=True)
    res_id = fields.Integer(string='Resource ID', required=True, tracking=True)
    file_size = fields.Integer(string='File Size', tracking=True, compute='_compute_file_size', store=True)
    object_name = fields.Char(string='Object Name', tracking=True)
    presigned_url = fields.Char(string='Presigned URL', compute='_compute_presigned_url')
    environment = fields.Selection(selection=[
        ('production', 'Production'),
        ('development', 'Development'),
        ('testing', 'Testing')
    ], string='Environment', tracking=True, compute='_compute_environment', store=True)

    @api.depends('object_name')
    def _compute_environment(self):
        for obj in self:
            environment = obj.object_name.split('/')[0] if obj.object_name else False
            obj.environment = environment

    def _prepare_amazon_s3_object(self):
        """Prepare the S3 object data."""
        return {
            'id': self.id,
            'name': self.name,
            'bucket_id': self.bucket_id.id,
            'mime_type': self.mime_type,
            'res_model': self.res_model,
            'res_id': self.res_id,
            'file_size': self.file_size or 0,  # Ensure file_size is always a number
            'object_name': self.object_name,
            'presigned_url': self.presigned_url,
            'create_uid': self.create_uid.name,
            'create_date': self.create_date.astimezone(pytz.timezone(self.env.user.tz)),
            'readonly': False,
        }

    def get_all_objects_by_model_and_id(self, res_model, res_id, isDict=True):
        """Get all objects for a specific model and ID."""
        data = []

        objects = self.search([('res_model', '=', res_model), ('res_id', '=', res_id)])

        if not isDict:
            return objects
        
        for obj in objects:
            data.append(obj._prepare_amazon_s3_object())

        return data
    
    def _get_presigned_url(self, mimetype):
        """Get a presigned URL for uploading to S3."""
        try:
            s3_client = self.bucket_id.get_s3_client()
            expiration = self.bucket_id.get_presigned_expiration()
            presigned_url = s3_client.generate_presigned_url(
                'get_object',
                Params={
                    'Bucket': self.bucket_id.name,
                    'Key': self.object_name,
                    'ResponseContentType': mimetype
                },
                ExpiresIn=expiration
            )
            return {
                "url": presigned_url,
                "object_name": self.object_name,
                "mimetype": mimetype
            }
        except ClientError as e:
            raise UserError(_("Failed to generate presigned URL: %s") % e)
        
    def unlink(self):
        """Override unlink to delete objects from S3."""
        for obj in self:
            try:
                environment = self.env['ir.config_parameter'].sudo().get_param('sgeede_amazon_s3_integration.sgeede_amazon_s3_environment')

                if obj.environment != environment:
                    continue

                obj.bucket_id.delete_object(obj.object_name)
            except (S3UploadFailedError, ClientError) as e:
                raise UserError(_("Failed to delete object from S3: %s") % e)
        return super(SgeedeAmazonObject, self).unlink()
        
    def _compute_presigned_url(self):
        """Compute the presigned URL for the object."""
        for obj in self:
            if obj.object_name:
                try:
                    presigned_url = obj._get_presigned_url(obj.mime_type)
                    obj.presigned_url = presigned_url.get('url')
                except UserError as e:
                    obj.presigned_url = str(e)
            else:
                obj.presigned_url = ''

    @api.depends('object_name')
    def _compute_file_size(self):
        """Compute the file size of the object."""
        for obj in self:
            if obj.object_name:
                try:
                    s3_client = obj.bucket_id.get_s3_client()
                    response = s3_client.head_object(Bucket=obj.bucket_id.name, Key=obj.object_name)
                    obj.file_size = response['ContentLength']
                except ClientError as e:
                    obj.file_size = 0
            else:
                obj.file_size = 0

    def cron_check_file_size(self):
        """Cron job to check and update file sizes."""
        objects = self.search([('file_size', '=', 0)])
        for obj in objects:
            obj._compute_file_size()

    def action_restore_object(self):
        """Action to restore the object from S3."""
        for obj in self:
            try:
                s3_client = obj.bucket_id.get_s3_client()
                s3_client.restore_object(
                    Bucket=obj.bucket_id.name,
                    Key=obj.object_name,
                    RestoreRequest={'Days': 1, 'GlacierJobParameters': {'Tier': 'Standard'}}
                )

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Success'),
                        'message': _('The object has been restored successfully.'),
                        'type': 'success',
                        'sticky': False,
                    }
                }
                
            except ClientError as e:
                raise UserError(_("Failed to restore object from S3: %s") % e)
            
    