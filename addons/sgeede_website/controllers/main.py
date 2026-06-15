from collections import defaultdict, Counter
from itertools import product as cartesian_product
import json
import base64
import logging
import odoo
import time
from datetime import datetime
from dateutil.relativedelta import relativedelta 
from werkzeug.exceptions import Forbidden, NotFound
from odoo.exceptions import UserError
from werkzeug.urls import url_decode, url_encode, url_parse
from werkzeug.utils import redirect
from odoo.http import request
from odoo import http, _
from odoo.http import request, Response
import requests

class Main(http.Controller):

    @http.route('/', type='http', website=True, auth='public', csrf=False)
    def initial(self, code="id"):
        return request.render('sgeede_website.home_layout', {'code': code})

    @http.route('/id', type='http', website=True, auth='public', csrf=False)
    def homeSG(self, code='id'):
        return request.render('sgeede_website.home_layout', {'code': code})
    
    @http.route('/sg', type='http', website=True, auth='public', csrf=False)
    def homeID(self, code='sg'):
        return request.render('sgeede_website.home_layout', {'code': code})
    
    @http.route(['/page/about-us', '/<string:code>/page/about-us'], type='http', website=True, auth='public', csrf=False)
    def about_us(self, code='sg'):
        return request.render('sgeede_website.about_us_layout', {'code': code})
    
    @http.route(['/page/client', '/<string:code>/page/client'], type='http', website=True, auth='public', csrf=False)
    def client(self, code='sg'):
        return request.render('sgeede_website.client_layout', {'code': code})

    @http.route(['/page/partner', '/<string:code>/page/partner'], type='http', website=True, auth='public', csrf=False)
    def partner(self, code='sg'):
        return request.render('sgeede_website.partner_layout', {'code': code})
    
    @http.route('/page/news-blog', type='http', website=True, auth='public', csrf=False)
    def blog(self, code='sg'):
        return request.render('sgeede_website.blog_layout', {'code': code})
    
    @http.route(['/page/erp-software', '/<string:code>/page/erp-software'], type='http', website=True, auth='public', csrf=False)
    def erp_software(self, code='sg'):
        return request.render('sgeede_website.erp_layout', {'code': code})
    
    @http.route(['/page/ec-software', '/<string:code>/page/ec-software'], type='http', website=True, auth='public', csrf=False)
    def ec_software(self, code='sg'):
        return request.render('sgeede_website.ec_layout', {'code': code})
    
    @http.route(['/page/manufacture', '/<string:code>/page/manufacture'], type='http', website=True, auth='public', csrf=False)
    def manufacture(self, code='sg'):
        return request.render('sgeede_website.manufacture_layout', {'code': code})
    
    @http.route(['/page/odoo', '/<string:code>/page/odoo'], type='http', website=True, auth='public', csrf=False)
    def odoo(self, code='sg'):
        return request.render('sgeede_website.odoo_layout', {'code': code})
    
    def get_visitor_address(self, ipAddress):
        url = f'https://apiip.net/api/check?ip={ipAddress}&accessKey=bf60730b-aad2-4a73-b96d-a1dce97827d2'
        countryCode = ''
        try:
            response = requests.get(url)
            data = response.json()
            if data.get('countryCode', False):
                countryCode = data['countryCode']
        except Exception as e:
            pass
        
        return countryCode

