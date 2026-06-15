from odoo import models
from odoo.modules.module import get_module_resource
from PIL import Image
import io
import base64

class XFInvoiceReportXlsx(models.AbstractModel):
    _name = 'report.xingfloor_custom.xf_invoice_report_xlsx'
    _inherit = 'report.report_xlsx.abstract'

    def generate_xlsx_report(self, workbook, data, invoices):
        for invoice in invoices:
            self._generate_invoice_sheet(workbook, invoice)

    def _generate_invoice_sheet(self, workbook, invoice):
        sheet_name = invoice.name.replace('/', '_')[:31] if invoice.name else "Invoice"
        sheet = workbook.add_worksheet(sheet_name)
        sheet.set_default_row(15)

        # Formats
        bold = workbook.add_format({'bold': True, 'font_size': 10})
        bold_center = workbook.add_format({'bold': True, 'align': 'center', 'valign': 'vcenter', 'font_size': 10})
        bold_right = workbook.add_format({'bold': True, 'align': 'right', 'valign': 'vcenter', 'font_size': 10})
        
        header_format = workbook.add_format({
            'bold': True,
            'align': 'center',
            'valign': 'vcenter',
            'fg_color': '#763131',
            'font_color': 'white',
            'border': 1,
            'font_size': 10
        })
        
        cell_format = workbook.add_format({'font_size': 10, 'valign': 'top', 'text_wrap': True})
        cell_center = workbook.add_format({'align': 'center', 'valign': 'vcenter', 'font_size': 10})
        cell_center_top = workbook.add_format({'align': 'center', 'valign': 'top', 'font_size': 10})
        cell_right = workbook.add_format({'align': 'right', 'valign': 'vcenter', 'font_size': 10})
        cell_amount = workbook.add_format({'align': 'right', 'valign': 'vcenter', 'num_format': '#,##0.00', 'font_size': 10})
        
        cell_border_center = workbook.add_format({'align': 'center', 'valign': 'top', 'border': 1, 'font_size': 10})
        cell_border_right = workbook.add_format({'align': 'right', 'valign': 'top', 'border': 1, 'font_size': 10})
        cell_border_amount = workbook.add_format({'align': 'right', 'valign': 'top', 'border': 1, 'num_format': '#,##0.00', 'font_size': 10})
        
        title_format = workbook.add_format({'bold': True, 'font_size': 24, 'align': 'left', 'valign': 'vcenter'})
        subtitle_format = workbook.add_format({'font_size': 14, 'align': 'left', 'valign': 'vcenter'})
        footer_header_format = workbook.add_format({'bold': True, 'font_size': 10, 'valign': 'top'})
        footer_text_format = workbook.add_format({'font_size': 10, 'valign': 'top'})
        footer_link_format = workbook.add_format({'font_size': 10, 'color': 'blue', 'underline': True, 'valign': 'top'})

        # Column widths
        sheet.set_column('A:A', 15)  # NO - Adjusted for Header Labels
        sheet.set_column('B:B', 65)  # DESCRIPTION
        sheet.set_column('C:C', 15)  # QTY
        sheet.set_column('D:D', 18)  # UNIT PRICE
        sheet.set_column('E:E', 15)  # DISC / AMOUNT
        sheet.set_column('F:F', 18)  # AMOUNT

        # --- Header Section (Logo & Title) ---
        if invoice.company_id.logo:
            img_data = base64.b64decode(invoice.company_id.logo)
            image_stream = io.BytesIO(img_data)
            sheet.insert_image('E1', 'logo.png', {'image_data': image_stream, 'x_scale': 0.12, 'y_scale': 0.08})

        sheet.write('A1', "Tax Invoice", title_format)
        sheet.write('A2', "No. " + (invoice.name or ""), subtitle_format)
        
        row = 6

        # --- Header Section (Customer Info) ---
        # Roughly matching the layout in XML
        
        # Customer
        sheet.write(row, 0, "Customer", bold)
        sheet.write(row, 1, ": " + (invoice.partner_id.parent_id.name if invoice.partner_id.parent_id else invoice.partner_id.name or ""), cell_format)
        
        # Salesperson (Right side)
        sheet.write(row, 3, "Salesperson", bold)
        other_users = ", ".join([u.name for u in invoice.other_user_ids]) if invoice.other_user_ids else "-"
        sheet.write(row, 4, ": " + other_users, cell_format)
        row += 1

        # Address
        address = ""
        partner = invoice.partner_id.parent_id or invoice.partner_id
        if partner:
            addr_parts = [partner.street, partner.street2, partner.zip, partner.country_id.name if partner.country_id else False]
            address = " ".join([p for p in addr_parts if p])
            
        sheet.write(row, 0, "Address", bold)
        sheet.write(row, 1, ": " + address, cell_format)

        # Payment Terms (Right side)
        sheet.write(row, 3, "Payment Terms", bold)
        sheet.write(row, 4, ": " + (invoice.invoice_payment_term_id.name if invoice.invoice_payment_term_id else "-"), cell_format)
        row += 1

        # Attention
        sheet.write(row, 0, "Attention", bold)
        sheet.write(row, 1, ": " + (invoice.attention or "-"), cell_format)
        
        # Laying Direction (Right side)
        sheet.write(row, 3, "Laying Direction", bold)
        sheet.write(row, 4, ": " + (invoice.laying_direction or ""), cell_format)
        row += 1

        # Mobile Number
        sheet.write(row, 0, "Mobile Number", bold)
        sheet.write(row, 1, ": " + (invoice.partner_id.phone or "-"), cell_format)

        # Invoice Date (Right side)
        sheet.write(row, 3, "Invoice Date", bold)
        inv_date = invoice.invoice_date.strftime('%d/%m/%Y') if invoice.invoice_date else ""
        sheet.write(row, 4, ": " + inv_date, cell_format)
        row += 1

        # Deliveries
        sheet.write(row, 0, "Deliveries", bold)
        deliveries = ", ".join([d.name for d in invoice.delivery_orders]) if invoice.delivery_orders else "-"
        sheet.write(row, 1, ": " + deliveries, cell_format)
        
        # Installation Date (Right side)
        sheet.write(row, 3, "Installation Date", bold)
        inst_date = invoice.sale_id.installation_date.strftime('%d/%m/%Y') if invoice.sale_id and invoice.sale_id.installation_date else ""
        sheet.write(row, 4, ": " + inst_date, cell_format)
        row += 2

        # Line below Header
        section_border_top = workbook.add_format({'top': 1})
        header_border_row = 4
        for c in range(5):
             sheet.write(header_border_row, c, "", section_border_top)
             
        # Deliveries is at row 'row'
        row += 1
        # Divider Line above Jobsite
        for c in range(5):
             sheet.write(row, c, "", section_border_top)
        row += 1

        # Jobsite & Delivery Address
        if invoice.move_type != 'in_invoice':
             sheet.write(row, 0, "Jobsite Address", bold)
             sheet.write(row, 1, ": " + (invoice.jobsite_address or ""), cell_format)
             row += 1
             sheet.write(row, 0, "Delivery Address", bold)
             sheet.write(row, 1, ": " + (invoice.delivery_address or ""), cell_format)
             row += 2

        # --- Table Header ---
        sheet.write(row, 0, "NO", header_format)
        sheet.write(row, 1, "DESCRIPTION", header_format)
        sheet.write(row, 2, "QTY", header_format)
        sheet.write(row, 3, "UNIT PRICE", header_format)
        
        has_discount = any(l.discount > 0 for l in invoice.invoice_line_ids if not l.price_total_target and not l.is_lumpsum_line)
        idx_amount = 4
        if has_discount and not invoice.is_lumpsum:
            sheet.write(row, 4, "DISC", header_format)
            sheet.write(row, 5, "AMOUNT", header_format)
            idx_amount = 5
        else:
             # Adjust columns if no discount
             sheet.write(row, 4, "AMOUNT", header_format)
        
        row += 1

        # --- Lines ---
        
        grouped_lines = invoice.get_grouped_invoice_lines()

        if invoice.is_lumpsum:
            # Lumpsum Mode Logic
            non_lumpsum_lines = []
            for group in grouped_lines:
                line = group['main']
                # Filter similar to XML
                if line.display_type == 'product' \
                   and not line.product_id.is_hide_from_report \
                   and not line.is_lumpsum_line \
                   and not (False and (line.account_id == invoice.company_id.xf_rebate_account_id or line.account_id == invoice.company_id.xf_rebate_account_outdoor_id)): 
                   non_lumpsum_lines.append(group)
            
            for i, group in enumerate(non_lumpsum_lines):
                line = group['main']
                addons = group.get('addons', [])
                
                # NO
                sheet.write(row, 0, i + 1, cell_center_top)
                
                # DESCRIPTION
                desc = ""
                if line.supply_type_id:
                     desc += line.supply_install_id.display_name
                if line.supply_type_id and line.installation_type_id:
                     desc += " "
                if line.installation_type_id:
                     desc += line.installation_type_id.display_name # using display name or name
                
                # Override name check
                override_name = group.get('override_name', line.name)
                if invoice.move_type == 'in_invoice':
                     override_name = override_name.split(':', 1)[-1].lstrip()
                
                desc += "\n" + override_name
                if line.area:
                     desc += "\n" + str(line.area)
                
                for addon in addons:
                     desc += "\n- " + addon.name.replace('\n', ' ')
                
                sheet.write(row, 1, desc, cell_format)
                
                if i == 0:
                     # Calculate range for merge
                     start_row = row
                     end_row = row + len(non_lumpsum_lines) - 1
                     
                     if start_row != end_row:
                        sheet.merge_range(start_row, 2, end_row, 2, "Lump sum", cell_center)
                        sheet.merge_range(start_row, 3, end_row, 3, invoice.amount_untaxed, cell_amount)
                        sheet.merge_range(start_row, idx_amount, end_row, idx_amount, invoice.amount_untaxed, cell_amount)
                     else:
                        sheet.write(row, 2, "Lump sum", cell_center)
                        sheet.write(row, 3, invoice.amount_untaxed, cell_amount)
                        sheet.write(row, idx_amount, invoice.amount_untaxed, cell_amount)
                
                row += 1



        else:
            # Normal Mode Logic
            index = 0
            for group in grouped_lines:
                line = group['main']
                addons = group.get('addons', [])
                
                # Logic to skip lines based on display_type and hide flag
                if line.display_type == 'product' \
                   and not line.product_id.is_hide_from_report \
                   and not (False and (line.account_id == invoice.company_id.xf_rebate_account_id or line.account_id == invoice.company_id.xf_rebate_account_outdoor_id)):
                    
                    index += 1
                    
                    # NO
                    sheet.write(row, 0, index, cell_center_top)
                    
                    # DESCRIPTION
                    desc = ""
                    # similar construction to lumpsum but slightly different in XML structure provided
                    # Actually XML for normal mode also constructs name similarly
                    desc += line.supply_install_id.display_name if line.supply_install_id else ""
                    
                    override_name = group.get('override_name', line.name)
                    if invoice.move_type == 'in_invoice':
                         override_name = override_name.split(':', 1)[-1].lstrip()
                    desc += "\n" + override_name
                    
                    if line.area:
                         desc += "\n" + str(line.area)
                    
                    for addon in addons:
                         desc += "\n- " + addon.name.replace('\n', ' ')
                    
                    sheet.write(row, 1, desc.strip(), cell_format)
                    
                    # QTY
                    if line.price_total_target:
                        sheet.write(row, 2, "Lump sum", cell_center)
                        sheet.write(row, 3, "-", cell_center)
                        if has_discount:
                            sheet.write(row, 4, "-", cell_center)
                    else:
                        qty = group.get('override_qty', line.quantity)
                        uom = line.product_uom_id.name if line.product_uom_id else ""
                        sheet.write(row, 2, f"{qty} {uom}", cell_center)
                        
                        # UNIT PRICE
                        price_unit = group.get('override_unit_price', line.price_unit)
                        sheet.write(row, 3, price_unit, cell_amount)
                        
                        # DISCOUNT
                        if has_discount:
                            disc = group.get('override_discount', line.discount or 0)
                            sheet.write(row, 4, f"{disc}%", cell_center)

                    # AMOUNT
                    subtotal = group.get('override_subtotal', line.price_subtotal)
                    sheet.write(row, idx_amount, subtotal, cell_amount)
                    
                    row += 1

                elif line.display_type == 'line_section':
                    sheet.write(row, 0, line.name, bold)
                    row += 1
                elif line.display_type == 'line_note':
                    sheet.write(row, 0, line.name, cell_format)
                    row += 1

        row += 2

        # --- Footer / Totals ---
        
        # Left Side: Amount in Words, Remarks
        start_footer_row = row
        sheet.write(row, 1, "Amount In Words:", bold)
        row+=1
        sheet.write(row, 1, invoice.amount_in_words or "", cell_format)
        row+=2
        
        if invoice.is_floor_uneven:
             sheet.write(row, 1, "Remarks:", bold)
             row+=1
             remarks = "- Please note floor is uneven\n- If smooth compound is not done whether by other subcon or xingfloors, warranty is related deemed invalid\n- Additional labour and materials cost incurred are chargeable"
             sheet.write(row, 1, remarks, cell_format)
        
        # Right Side: Totals
        # We need to position this to the right columns (e.g. col 3,4,5)
        # Assuming layout based on previous columns
        
        r_total = start_footer_row
        col_label = idx_amount - 1
        col_value = idx_amount
        
        
        tax_totals = invoice.tax_totals
        
        for subtotal in tax_totals.get('subtotals', []):
             sheet.write(r_total, col_label, "Sub-Total", bold_right)
             sheet.write(r_total, col_value, subtotal.get('formatted_amount'), cell_amount)
             r_total += 1
        
        # Taxes
        for group in tax_totals.get('groups_by_subtotal', {}).values():
             for tax in group:
                  sheet.write(r_total, col_label, tax.get('tax_group_name'), cell_right)
                  sheet.write(r_total, col_value, tax.get('formatted_tax_group_amount'), cell_amount)
                  r_total += 1

        # Amount Total (with background color)
        total_format = workbook.add_format({
            'bold': True, 
            'align': 'right', 
            'valign': 'vcenter', 
            'font_size': 10,
            'fg_color': '#763131',
            'font_color': 'white'
        })
        total_amount_format = workbook.add_format({
            'bold': True,
            'align': 'right', 
            'valign': 'vcenter', 
            'num_format': '#,##0.00', 
            'font_size': 10,
            'fg_color': '#763131',
            'font_color': 'white'
        })

        sheet.write(r_total, col_label, "Total", total_format)
        sheet.write(r_total, col_value, invoice.amount_total, total_amount_format)
        r_total += 1
        
        # Payments
        if invoice.move_type != 'out_refund':
             if invoice.payment_state != 'invoicing_legacy':
                  amount_paid = invoice.amount_total - invoice.amount_residual
                  sheet.write(r_total, col_label, "Amount Paid", bold_right)
                  sheet.write(r_total, col_value, amount_paid, cell_amount)
                  r_total += 1
                  
                  payments_vals = invoice.sudo().invoice_payments_widget and invoice.sudo().invoice_payments_widget['content'] or []
                  for payment in payments_vals:
                       if payment['is_exchange'] == 0:
                            sheet.write(r_total, col_label, f"Paid On {payment['date']}", bold_right)
                            sheet.write(r_total, col_value, payment['amount'], cell_amount)
                            r_total += 1
                  
                  if len(payments_vals) > 0:
                        sheet.write(r_total, col_label, "Amount Due", bold_right)
                        sheet.write(r_total, col_value, invoice.amount_residual, cell_amount)
                        r_total += 1

        # Sync row position
        row = max(row, r_total) + 2
        
        if invoice.company_id.display_invoice_amount_total_words:
             sheet.write(row, col_value, "Total amount in words:", bold_right)
             row += 1
             sheet.write(row, col_value, invoice.amount_total_words, cell_right)
             row += 2
             
        # Narration
        if invoice.narration:
             sheet.write(row, 0, invoice.narration, cell_format)
             row += 2
             
        # Bank Details & QR
        # Simplified Bank Details
        company = invoice.company_id
        qr_start_row = row # Anchor for QR code
        
        sheet.write(row, 1, "We accept the following payment methods:", bold)
        row += 1
        sheet.write(row, 1, f"Account No : {company.bank_id.name or '-'} {company.acc_number or '-'}", cell_format)
        row += 1
        sheet.write(row, 1, f"Account Name : {company.acc_holder_name or '-'}", cell_format)
        row += 1
        sheet.write(row, 1, f"Currency : {company.currency_id.name or '-'}", cell_format)
        row += 1
        sheet.write(row, 1, f"UEN : {company.uen or '-'}", cell_format)
        row += 1
        sheet.write(row, 1, f"Email : {company.bank_email or '-'}", cell_format)
        
        # QR Code
        if company.paynow_qr:
             img_data = base64.b64decode(company.paynow_qr)
             image = io.BytesIO(img_data)
             # Insert at start row, Column A
             sheet.insert_image(qr_start_row, 0, "qr_code.png", {'image_data': image, 'x_scale': 0.6, 'y_scale': 0.6})

        # --- Footer Section (Company Info & Social Media) ---
        row += 2 # Spacer
        
        # Divider Line
        border_top = workbook.add_format({'top': 1})
        sheet.write(row, 0, "", border_top) # Start line
        for c in range(1, 5): # Extend line across columns A-E
             sheet.write(row, c, "", border_top)
        
        row += 1
        
        # Company Info (Left)
        c_addr = invoice.company_id
        addr_lines = []
        
        # Address Construction
        if c_addr.street: addr_lines.append(c_addr.street.upper())
        # Merge street2, zip, country appropriately
        line2 = []
        if c_addr.street2: line2.append(c_addr.street2.upper())
        if c_addr.zip: line2.append(c_addr.zip)
        if c_addr.country_id: line2.append(c_addr.country_id.name.upper())
        if line2: addr_lines.append(", ".join(line2) + ".")
        
        full_addr = ", ".join(addr_lines)
        sheet.write(row, 0, full_addr, footer_text_format)
        
        row += 1
        
        phone = c_addr.phone or "-"
        email = c_addr.email or c_addr.bank_email or "-" # Use bank_email as fallback or primary if preferred
        
        sheet.write(row, 0, "Phone", footer_text_format)
        sheet.write(row, 1, ": " + phone, footer_text_format)
        row += 1
        sheet.write(row, 0, "E-mail", footer_text_format)
        sheet.write(row, 1, ": " + email, footer_text_format)
        
        # Terms & Conditions Link (Center/Bottom of left block)
        row += 1
        sheet.write_url(row, 1, "www.xingfloors.sg/terms", footer_link_format, string="Terms & Conditions : www.xingfloors.sg/terms")

        # Social Media (Right Side - align with E/F columns)
        
        social_row = row - 3 # Align with top of footer
        col_social = 3 # Column D (Moved left from 4/E)
        
        # Function to write social link
        # Function to insert icon
        def insert_icon(r, filename, target_h=18.0):
             img_path = get_module_resource('xingfloor_custom', 'static/src/img', filename)
             if img_path:
                 try:
                     # Dynamic scaling with auto-cropping
                     with Image.open(img_path) as img:
                         # Crop to content (remove transparent padding)
                         bbox = img.getbbox()
                         if bbox:
                             img = img.crop(bbox)
                         
                         w, h = img.size
                         scale = target_h / h
                         
                         # Save cropped image to stream
                         image_stream = io.BytesIO()
                         img.save(image_stream, format='PNG')
                         image_stream.seek(0)
                         
                         sheet.insert_image(r, col_social, filename, {'image_data': image_stream, 'x_scale': scale, 'y_scale': scale, 'x_offset': 5})
                 except Exception:
                     # Fallback if PIL fails
                     sheet.insert_image(r, col_social, img_path, {'x_scale': 0.05, 'y_scale': 0.05, 'x_offset': 5})

        # Facebook
        if c_addr.social_facebook:
             insert_icon(social_row, "Facebook_icon.png")
             sheet.write(social_row, col_social + 1, "XingFloors", footer_text_format) 
             social_row += 1
             
        # Youtube
        if c_addr.social_youtube:
             insert_icon(social_row, "YouTube_icon.png", target_h=14.0)
             sheet.write(social_row, col_social + 1, "@xingfloors", footer_text_format)
             social_row += 1
             
        # Website 
        if c_addr.website:
             insert_icon(social_row, "Website_icon.png")
             clean_web = c_addr.website.replace('https://', '').replace('http://', '').rstrip('/')
             sheet.write(social_row, col_social + 1, clean_web, footer_text_format)
             social_row += 1
             
        # Instagram
        if c_addr.social_instagram:
             insert_icon(social_row, "Instagram_icon.png") 
             sheet.write(social_row, col_social + 1, "xingfloors", footer_text_format)
             social_row += 1

        # Whatsapp
        if c_addr.mobile:
             insert_icon(social_row, "Whatsapp_icon.png")
             sheet.write(social_row, col_social + 1, c_addr.mobile, footer_text_format)
             social_row += 1

