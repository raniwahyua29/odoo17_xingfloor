# -*- coding: utf-8 -*-
import boto3
from botocore.config import Config
from odoo import http
from odoo.http import Controller, request

class Main(Controller):
    def search_context(self, query):
        return 'Not found'

    @http.route(['/emmerxion/ai'], type='http', auth="user", website=True)
    def emmerxion_ai(self, **kw):
        company = request.env.company
        intro_msg = company.ai_intro_msg

        return request.render("emmerxion_ai_custom.emmerxion_ai_chat", {'intro_msg': intro_msg})

    @http.route(['/emmerxion/ai/generate'], type='json', auth='user', methods=['POST'], website=True, csrf=False)
    def emmerxion_ai_generate(self, **kw):
        conversation_obj = request.env['emmerxion.ai.conversation'].sudo()
        message_obj = request.env['emmerxion.ai.conversation.message'].sudo()

        system = [{'text': request.website.company_id.ai_system_prompt}]
        config = Config(region_name='us-east-1')
        bedrock_client = boto3.client('bedrock-runtime', config=config)
        bedrock_agent_client = boto3.client('bedrock-agent-runtime', config=config)

        messages = []
        conversation = conversation_obj.search([('user_id', '=', request.env.user.id), ('active', '=', True)])
        if conversation:
            messages = message_obj.search([('conversation_id', '=', conversation.id)], order='timestamp desc', limit=50)
            for message in reversed(messages):
                messages.append({
                    'role': message.sender,
                    'content': [{'text': message.message}]
                })

        messages.append({
            'role': 'user',
            'content': [{'text': kw.get('content')}]
        })
        model_id = 'anthropic.claude-3-5-sonnet-20240620-v1:0'
        tools = {'tools': [{
            'toolSpec': {
                'name': 'search_context',
                'description': 'Retrieves context related information from database. Use this tool whenever there is query about products that you need to retrieve to provide information. The tool will look through and return generative text from context.',
                'inputSchema': {
                    'json': {
                        'type': 'object',
                        'properties': {
                            'query': {
                                'type': 'string',
                                'description': 'Essential query to perform RAG.'
                            },
                        },
                        'required': ['query']
                    }
                }
            }
        }]}

        response = bedrock_client.converse(
            modelId=model_id,
            messages=messages,
            system=system,
            toolConfig=tools
        )
        output_message = response['output']['message']
        messages.append(output_message)

        if response['stopReason'] == 'tool_use':
            tool_requests = response['output']['message']['content']
            for tool_request in tool_requests:
                if 'toolUse' in tool_request:
                    tool = tool_request['toolUse']

                    if tool['name'] == 'search_context':
                        res = self.search_context(tool['input']['query'])
                        tool_result = {
                            'toolUseId': tool['toolUseId'],
                            'content': [{'text': res}]
                        }

                        tool_result_message = {
                            'role': 'user',
                            'content': [{'toolResult': tool_result}]
                        }
                        messages.append(tool_result_message)

                        # Send the tool result to the model.
                        response = bedrock_client.converse(
                            modelId=model_id,
                            messages=messages,
                            system=system,
                            toolConfig=tools
                        )
                        output_message = response['output']['message']

        return output_message['content']