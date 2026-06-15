# -*- coding: utf-8 -*-
from collections import OrderedDict
from zlib import error as zlib_error

from odoo import api, models, _
from odoo.exceptions import UserError
from odoo.tools import pdf
from PyPDF2 import PdfFileReader, PdfFileWriter
import io


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        report = self._get_report(report_ref)
        moves = self.env['account.move'].browse(res_ids or [])

        standard_invoice_reports = (
            'account.report_invoice_with_payments', 
            'account.report_invoice', 
            'xingfloor_custom.report_invoice_without_rebate', 
            'xingfloor_custom.report_invoices_used_qty'
            'xingfloor_custom.report_invoices_rental_deposit'
        )

        is_force_vendor_fmt = report.report_name == 'xingfloor_custom.report_supplier'

        is_conditional_vendor_fmt = (
            report.report_name in standard_invoice_reports 
            and all(m.move_type == 'in_invoice' for m in moves)
        )

        if is_force_vendor_fmt or is_conditional_vendor_fmt:
            
            fmt = self.env.ref('xingfloor_custom.xf_paperformat_vendor_bill')

            report_copy = report.copy({
                'paperformat_id': fmt.id,
            })

            pdf, out_type = super(IrActionsReport, report_copy)._render_qweb_pdf(
                report_copy.id, res_ids, data
            )

            report_copy.unlink()
            return pdf, out_type

        return super()._render_qweb_pdf(report_ref, res_ids, data)

    def _render_qweb_pdf_prepare_streams(self, report_ref, data, res_ids=None): 
        result = super()._render_qweb_pdf_prepare_streams(report_ref, data, res_ids=res_ids)

        allowed_reports = [
            'sale.report_saleorder',
            'sale.report_saleorder_raw',
            'account.report_invoice',
            'account.report_invoice_with_payments',
            'xingfloor_custom.report_invoice_without_rebate',
            'xingfloor_custom.report_saleorder_without_unit_price',
            'xingfloor_custom.report_invoices_used_qty',
            'xingfloor_custom.report_invoices_rental_deposit',
            'sale.report_saleorder_pro_forma',
        ]

        report = self._get_report(report_ref)
        if report.report_name not in allowed_reports:
            return result

        orders = self.env[report.model].browse(res_ids or [])

        report_terms_ref = 'xingfloor_custom.action_report_terms'

        for order in orders:

            if hasattr(order, 'move_type') and order.move_type in ('in_invoice', 'in_refund'):
                continue

            stream_data = result.get(order.id)
            if not stream_data or not stream_data.get('stream'):
                continue

            main_pdf_stream = stream_data['stream']

            context_data = {'doc': order, 'docs': [order]}

            terms_pdf_data, _ = self.env['ir.actions.report']._render_qweb_pdf(
                report_terms_ref, [order.id], data=context_data)

            writer = PdfFileWriter()
            self._add_pages_to_writer(writer, main_pdf_stream.getvalue())
            self._add_pages_to_writer(writer, terms_pdf_data)

            merged_stream = io.BytesIO()
            writer.write(merged_stream)

            result[order.id]['stream'] = io.BytesIO(merged_stream.getvalue())

        return result

    def _add_pages_to_writer(self, writer, pdf_content):
        reader = PdfFileReader(io.BytesIO(pdf_content), strict=False)
        for page_num in range(reader.getNumPages()):
            writer.addPage(reader.getPage(page_num))

    def _is_invoice_report(self, report_ref):
        return self._get_report(report_ref).report_name in ('account.report_invoice_with_payments', 'account.report_invoice', 'xingfloor_custom.report_invoice_without_rebate', 'xingfloor_custom.report_invoices_used_qty', 'xingfloor_custom.report_invoices_rental_deposit')
