# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.tools.translate import _
from odoo.exceptions import UserError, ValidationError
import boto3

class SgeedeSyncAWSServer(models.TransientModel):
    _name = 'sgeede.sync.aws.server'

    def action_sync_aws_server(self):
        sgeedeAWSObj = self.env['sgeede.aws.server'].sudo()
        company = self.env.user.company_id
        
        region_name = company.aws_region_name
        aws_access_key_id = company.aws_access_key_id
        aws_secret_access_key = company.aws_secret_access_key

        if not region_name or not aws_access_key_id or not aws_secret_access_key:
            raise UserError(_('Please configure AWS key on your company!'))

        list_server = []
        ec2_client = boto3.client(
            'ec2',
            aws_access_key_id=aws_access_key_id,
            aws_secret_access_key=aws_secret_access_key,
            region_name=region_name
        )
        ec2_response = ec2_client.describe_instances()
        for reservation in ec2_response['Reservations']:
            for instance in reservation['Instances']:
                for tag in instance['Tags']:
                    list_server.append(tag['Value'])
                    res = sgeedeAWSObj.search([('name', '=', tag['Value'])])
                    if not res:
                        sgeedeAWSObj.create({
                            'name': tag['Value'],
                            'is_api' : True,
                        })

        lightsail_client = boto3.client(
            'lightsail',
            aws_access_key_id=aws_access_key_id,
            aws_secret_access_key=aws_secret_access_key,
            region_name=region_name
        )
        # lightsail_response = lightsail_client.get_instances()
        lightsail_paginator = lightsail_client.get_paginator('get_instances')
        for page in lightsail_paginator.paginate():
            for instance in page['instances']:
                list_server.append(instance['name'])
                res = sgeedeAWSObj.search([('name', '=', instance['name'])])
                if not res:
                    sgeedeAWSObj.create({
                        'name': instance['name'],
                        'is_api' : True,
                    })

        # servers = sgeedeAWSObj.search([('name', 'not in', list_server)])
        # if servers:
        #     servers.unlink()

        action = self.env['ir.actions.act_window']._for_xml_id('sgeede_custom.action_sgeede_aws_server')
        return action

