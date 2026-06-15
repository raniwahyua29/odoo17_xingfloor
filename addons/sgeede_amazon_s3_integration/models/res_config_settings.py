from odoo import _, api, fields, models
import uuid

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    sgeede_amazon_s3_access_key = fields.Char(
        string='Amazon S3 Access Key',
        config_parameter='sgeede_amazon_s3_integration.sgeede_amazon_s3_access_key',
        help="Enter your Amazon S3 Access Key here."
    )
    sgeede_amazon_s3_secret_key = fields.Char(
        string='Amazon S3 Secret Key',
        config_parameter='sgeede_amazon_s3_integration.sgeede_amazon_s3_secret_key',
        help="Enter your Amazon S3 Secret Access Key here."
    )
    sgeede_amazon_s3_region = fields.Char(
        string='Amazon S3 Region',
        config_parameter='sgeede_amazon_s3_integration.sgeede_amazon_s3_region',
        help="Enter the Amazon S3 region where your bucket is located."
    )
    sgeede_amazon_s3_bucket_id = fields.Many2one(
        'sgeede.amazon.bucket',
        string='Amazon S3 Bucket',
        config_parameter='sgeede_amazon_s3_integration.sgeede_amazon_s3_bucket_id',
        help="Select the Amazon S3 bucket to use for file storage."
    )
    sgeede_amazon_s3_presigned_expiration = fields.Integer(
        string='Presigned URL Expiration (seconds)',
        config_parameter='sgeede_amazon_s3_integration.presigned_expiration',
        help="Set the expiration time for presigned URLs (max 604800 seconds, default 3600)."
    )
    sgeede_amazon_s3_environment = fields.Selection(
        selection=[
            ('production', 'Production'),
            ('development', 'Development'),
            ('testing', 'Testing')
        ],
        string='Environment',
        config_parameter='sgeede_amazon_s3_integration.sgeede_amazon_s3_environment',
        help="Select the environment for Amazon S3 integration."
    )
    sgeede_amazon_s3_unique_key = fields.Char(
        string='Unique Key',
        config_parameter='sgeede_amazon_s3_integration.sgeede_amazon_s3_unique_key',
        help="Enter a unique key for Amazon S3 integration."
    )

    def generate_unique_key(self):
        """Generate a unique key for Amazon S3 integration."""
        
        unique_key = str(uuid.uuid4())
        self.env['ir.config_parameter'].sudo().set_param('sgeede_amazon_s3_integration.sgeede_amazon_s3_unique_key', unique_key)