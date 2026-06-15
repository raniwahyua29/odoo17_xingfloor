# -*- coding: utf-8 -*-
import os
import io
import boto3
import base64
import botocore
from odoo import api, fields, models
from typing import Optional
from botocore.config import Config

def get_aws_client(
    assumed_role: Optional[str] = None,
    region: Optional[str] = None,
    client_type: Optional[str] = None
):
    """Create a boto3 client for Amazon Bedrock, with optional configuration overrides

    Parameters
    ----------
    assumed_role :
        Optional ARN of an AWS IAM role to assume for calling the Bedrock service. If not
        specified, the current active credentials will be used.
    region :
        Optional name of the AWS Region in which the service should be called (e.g. "us-east-1").
        If not specified, AWS_REGION or AWS_DEFAULT_REGION environment variable will be used.
    runtime :
        Optional choice of getting different client to perform operations with the Amazon Bedrock service.
    """
    if region is None:
        target_region = os.environ.get("AWS_REGION", os.environ.get("AWS_DEFAULT_REGION"))
    else:
        target_region = region

    print(f"Create new client\n  Using region: {target_region}")
    session_kwargs = {"region_name": target_region}
    client_kwargs = {**session_kwargs}

    profile_name = os.environ.get("AWS_PROFILE")
    if profile_name:
        print(f"  Using profile: {profile_name}")
        session_kwargs["profile_name"] = profile_name

    retry_config = Config(
        region_name=target_region,
        retries={
            "max_attempts": 10,
            "mode": "standard",
        },
    )
    session = boto3.Session(**session_kwargs)

    if assumed_role:
        print(f"  Using role: {assumed_role}", end='')
        sts = session.client("sts")
        response = sts.assume_role(
            RoleArn=str(assumed_role),
            RoleSessionName="langchain-llm-1"
        )
        print(" ... successful!")
        client_kwargs["aws_access_key_id"] = response["Credentials"]["AccessKeyId"]
        client_kwargs["aws_secret_access_key"] = response["Credentials"]["SecretAccessKey"]
        client_kwargs["aws_session_token"] = response["Credentials"]["SessionToken"]

    bedrock_client = session.client(
        service_name=client_type or 'bedrock-runtime',
        config=retry_config,
        **client_kwargs
    )

    print("boto3 Bedrock client successfully created!")
    print(bedrock_client._endpoint)
    return bedrock_client

class EmmerxionAiKnowledge(models.Model):
    _name = 'emmerxion.ai.knowledge'
    _description = 'AI Knowledge'

    def action_upload_knowledge(self):
        s3_client = get_aws_client(
            region='ap-southeast-1',
            client_type='s3' 
        )
        bucket_name = self.env.company.ai_s3_bucket

        for knowledge in self:
            metadata = {}
            file_path = 'rag/' + str(knowledge.id) + '_' + knowledge.name.replace('.pdf', '') + '.pdf'
            attachment = io.BytesIO(base64.decodebytes(knowledge.attachment))

            if knowledge.ai_knowledge_metadata_ids:
                metadata = {'Metadata': {metadata.name: metadata.value for metadata in knowledge.ai_knowledge_metadata_ids}}

            s3_client.upload_fileobj(attachment, bucket_name, file_path, ExtraArgs=metadata)
            try:
                response = s3_client.head_object(Bucket=bucket_name, Key=file_path)
                knowledge.write({
                    'is_uploaded': True,
                    'is_update_required': True,
                    'etag': response['ETag'].strip('"')
                })
            except botocore.exceptions.ClientError as e:
                raise UserError('File failed to upload! Error: %s' % e)

        return True

    name = fields.Char('Name')
    attachment = fields.Binary('Attachment')
    company_id = fields.Many2one('res.company', 'Company', default=lambda self: self.env.company)
    etag = fields.Char('Entity Tag (Etag)')
    is_uploaded = fields.Boolean('Uploaded to S3')
    is_update_required = fields.Boolean('Update Required')
    ai_knowledge_metadata_ids = fields.One2many('emmerxion.ai.knowledge.metadata', 'ai_knowledge_id', 'Metadata')

class EmmerxionAiKnowledgeMetadata(models.Model):
    _name = 'emmerxion.ai.knowledge.metadata'
    _description = 'AI Knowledge Metadata'

    name = fields.Char('Key')
    value = fields.Char('Value')
    ai_knowledge_id = fields.Many2one('emmerxion.ai.knowledge', 'Knowledge')