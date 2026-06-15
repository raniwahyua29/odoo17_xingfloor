from odoo import fields, models, api, _
from datetime import timedelta, datetime, date

import xlsxwriter 

class XfSalesTeamReportXlsx(models.AbstractModel):
    _name = 'report.xingfloor_custom.xf_sales_team_report_xlsx'
    _description = 'Xingfloor Sales Team Report Xlsx'
    _inherit = 'report.report_xlsx.abstract'

    
    def generate_xlsx_report(self, workbook, data, wizard):
        def daterange(start_date, end_date):
            days = int((end_date - start_date).days) + 1
            for n in range(days):
                yield start_date + timedelta(n)

        for obj in wizard:
            stary_year = obj.start_date.year
            start_month_name = obj.start_date.strftime('%B')
            start_date = obj.start_date
            end_date = obj.end_date
            sheet = workbook.add_worksheet('Subcon Report')
            sheet.set_column(0, 0, 20)
           
            sales_team_ids = self.env['crm.team'].search([
                ('alias_name', 'in', ['sales-team-a', 'sales-team-b'])
            ], order='name asc')

            sales_team_a_members = sales_team_ids.filtered(lambda x: x.alias_name == 'sales-team-a').member_ids
            sales_team_b_members = sales_team_ids.filtered(lambda x: x.alias_name == 'sales-team-b').member_ids
            all_sales_team_members = sales_team_a_members + sales_team_b_members

            column = 1
            for sales_team in all_sales_team_members:
                sheet.set_column(column, column, 20)
                column += 1
            
            sheet.set_column(column, column, 20)
            column += 1
            sheet.set_column(column, column, 20)
            column += 1
            sheet.set_column(column, column, 20)
                
            title1 = workbook.add_format()
            title1.set_bold()
            # title1.set_border(1)
            title1.set_align('center')
            title1.set_align('vcenter')
            title1.set_text_wrap()
            title1.set_font_size(11)
            title1.set_underline(1)
            title2 = workbook.add_format({'fg_color':'#95003a', 'font_color': '#FFFFFF','font_name': 'Montserrat Medium'})
            title2.set_font_size(10)
            title2.set_align('left')
            title2.set_align('vcenter')
            title2.set_text_wrap()
            title2.set_align('Arial')
            title2.set_bold()
            title3 = workbook.add_format()
            title3.set_bold()
            title3.set_border(1)
            title3.set_align('left')
            title3.set_align('vcenter')
            title3.set_text_wrap()
            title3.set_font_size(10)
            title4 = workbook.add_format()
            title4.set_bold()
            title4.set_align('center')
            title4.set_align('vcenter')
            title4.set_text_wrap()
            title4.set_font_size(8)
            title4.set_top(1)
            title4.set_bottom(1)
            content1 = workbook.add_format()
            # content1.set_border(1)
            content1.set_align('center')
            content1.set_align('vcenter')
            content1.set_text_wrap()
            content1.set_font_size(8)
            content2 = workbook.add_format()
            content2.set_border(1)
            content2.set_align('left')
            content2.set_align('vcenter')
            content2.set_text_wrap()
            content2.set_font_size(8)
            content3 = workbook.add_format()
            # content3.set_border(1)
            content3.set_align('right')
            content3.set_align('vcenter')
            content3.set_text_wrap()
            content3.set_font_size(8)
            content3_red = workbook.add_format()
            # content3.set_border(1)
            content3_red.set_align('right')
            content3_red.set_align('vcenter')
            content3_red.set_text_wrap()
            content3_red.set_font_size(8)
            content3_red.set_font_color('red')
            content_red = workbook.add_format()
            content_red.set_align('center')
            content_red.set_align('vcenter')
            content_red.set_text_wrap()
            content_red.set_font_size(8)
            content_red.set_font_color('red')
            table_currency_idr = workbook.add_format({'align': 'right','border':0, 'font_size':8, 'valign': 'vcenter','font_color': 'black'})
            table_currency_idr.set_num_format('_-"S$"* #,##0_-;-"S$"* #,##0_-;_-"S$"* "-"_-;_-@')


            plain_text_format = workbook.add_format()
            plain_text_format.set_font_color('black')
            plain_text_format.set_align('center')
            plain_text_format.set_align('vcenter')
            plain_text_format.set_text_wrap()
            plain_text_format.set_font_size(11)
            plain_text_format.set_border(1)
            
            plain_text_format_without_border = workbook.add_format()
            plain_text_format_without_border.set_font_color('black')
            plain_text_format_without_border.set_align('center')
            plain_text_format_without_border.set_align('vcenter')
            plain_text_format_without_border.set_text_wrap()
            plain_text_format_without_border.set_font_size(11)

            plain_text_format_without_border_currency = workbook.add_format()
            plain_text_format_without_border_currency.set_font_color('black')
            plain_text_format_without_border_currency.set_align('center')
            plain_text_format_without_border_currency.set_align('vcenter')
            plain_text_format_without_border_currency.set_text_wrap()
            plain_text_format_without_border_currency.set_font_size(11)
            plain_text_format_without_border_currency.set_num_format('_-"S$"* #,##0_-;-"S$"* #,##0_-;_-"S$"* "-"_-;_-@')



            sales_team_a_title = workbook.add_format()
            sales_team_a_title.set_bold()
            sales_team_a_title.set_align('center')
            sales_team_a_title.set_align('vcenter')
            sales_team_a_title.set_text_wrap()
            sales_team_a_title.set_font_size(14)
            sales_team_a_title.set_font_color('black')
            sales_team_a_title.set_bg_color('#FFF3CD')
            sales_team_a_title.set_border(1)

            sales_team_a_total_format = workbook.add_format()
            sales_team_a_total_format.set_bold()
            sales_team_a_total_format.set_align('center')
            sales_team_a_total_format.set_align('vcenter')
            sales_team_a_total_format.set_text_wrap()
            sales_team_a_total_format.set_font_size(11)
            sales_team_a_total_format.set_font_color('black')
            sales_team_a_total_format.set_bg_color('#FFF3CD')
            sales_team_a_total_format.set_right(1)

            sales_team_a_member_format = workbook.add_format()
            sales_team_a_member_format.set_align('center')
            sales_team_a_member_format.set_align('vcenter')
            sales_team_a_member_format.set_text_wrap()
            sales_team_a_member_format.set_font_size(11)
            sales_team_a_member_format.set_font_color('black')
            sales_team_a_member_format.set_bg_color('#FFF3CD')
            sales_team_a_member_format.set_bottom(1)

            sales_team_a_total_value = workbook.add_format()
            sales_team_a_total_value.set_text_wrap()
            sales_team_a_total_value.set_font_size(11)
            sales_team_a_total_value.set_bg_color('#FFF3CD')
            sales_team_a_total_value.set_num_format('_-"S$"* #,##0_-;-"S$"* #,##0_-;_-"S$"* "-"_-;_-@')
            sales_team_a_total_value.set_right(1)

            sales_team_b_title = workbook.add_format()
            sales_team_b_title.set_bold()
            sales_team_b_title.set_align('center')
            sales_team_b_title.set_align('vcenter')
            sales_team_b_title.set_text_wrap()
            sales_team_b_title.set_font_size(14)
            sales_team_b_title.set_font_color('black')
            sales_team_b_title.set_bg_color('#EEEEEE')
            sales_team_b_title.set_border(1)

            sales_team_b_total_format = workbook.add_format()
            sales_team_b_total_format.set_bold()
            sales_team_b_total_format.set_align('center')
            sales_team_b_total_format.set_align('vcenter')
            sales_team_b_total_format.set_text_wrap()
            sales_team_b_total_format.set_font_size(11)
            sales_team_b_total_format.set_font_color('black')
            sales_team_b_total_format.set_bg_color('#EEEEEE')
            sales_team_b_total_format.set_right(1)

            sales_team_b_member_format = workbook.add_format()
            sales_team_b_member_format.set_align('center')
            sales_team_b_member_format.set_align('vcenter')
            sales_team_b_member_format.set_text_wrap()
            sales_team_b_member_format.set_font_size(11)
            sales_team_b_member_format.set_font_color('black')
            sales_team_b_member_format.set_bg_color('#EEEEEE')
            sales_team_b_member_format.set_bottom(1)

            sales_team_b_total_value = workbook.add_format()
            sales_team_b_total_value.set_text_wrap()
            sales_team_b_total_value.set_font_size(11)
            sales_team_b_total_value.set_bg_color('#EEEEEE')
            sales_team_b_total_value.set_num_format('_-"S$"* #,##0_-;-"S$"* #,##0_-;_-"S$"* "-"_-;_-@')
            sales_team_b_total_value.set_right(1)

            grand_total_format = workbook.add_format()
            grand_total_format.set_bold()
            grand_total_format.set_align('center')
            grand_total_format.set_align('vcenter')
            grand_total_format.set_text_wrap()
            grand_total_format.set_font_size(11)
            grand_total_format.set_font_color('red')
            grand_total_format.set_bg_color('#FFFC03')
            grand_total_format.set_num_format('_-"S$"* #,##0_-;-"S$"* #,##0_-;_-"S$"* "-"_-;_-@')

            target_format = workbook.add_format()
            target_format.set_align('center')
            target_format.set_align('vcenter')
            target_format.set_text_wrap()
            target_format.set_font_size(11)
            target_format.set_font_color('black')
            target_format.set_bg_color('#FBE5D6')
            target_format.set_num_format('_-"S$"* #,##0_-;-"S$"* #,##0_-;_-"S$"* "-"_-;_-@')
            target_format.set_top(1)
            target_format.set_bottom(1)

            target_team_a_format = workbook.add_format()
            target_team_a_format.set_align('center')
            target_team_a_format.set_align('vcenter')
            target_team_a_format.set_text_wrap()
            target_team_a_format.set_font_size(11)
            target_team_a_format.set_font_color('black')
            target_team_a_format.set_bg_color('#FFF3CD')
            target_team_a_format.set_num_format('_-"S$"* #,##0_-;-"S$"* #,##0_-;_-"S$"* "-"_-;_-@')
            target_team_a_format.set_top(1)
            target_team_a_format.set_bottom(1)
            target_team_a_format.set_right(1)

            target_team_b_format = workbook.add_format()
            target_team_b_format.set_align('center')
            target_team_b_format.set_align('vcenter')
            target_team_b_format.set_text_wrap()
            target_team_b_format.set_font_size(11)
            target_team_b_format.set_font_color('black')
            target_team_b_format.set_bg_color('#EEEEEE')
            target_team_b_format.set_num_format('_-"S$"* #,##0_-;-"S$"* #,##0_-;_-"S$"* "-"_-;_-@')
            target_team_b_format.set_top(1)
            target_team_b_format.set_bottom(1)
            target_team_b_format.set_right(1)

            shortfall_title_format = workbook.add_format()
            shortfall_title_format.set_bold()
            shortfall_title_format.set_align('center')
            shortfall_title_format.set_align('vcenter')
            shortfall_title_format.set_text_wrap()
            shortfall_title_format.set_font_size(11)
            shortfall_title_format.set_font_color('red')
            shortfall_title_format.set_bg_color('#E4EDDD')
            
            shortfall_format = workbook.add_format()
            shortfall_format.set_bold()
            shortfall_format.set_align('center')
            shortfall_format.set_align('vcenter')
            shortfall_format.set_text_wrap()
            shortfall_format.set_font_size(11)
            shortfall_format.set_font_color('red')
            shortfall_format.set_bg_color('#E4EDDD')
            shortfall_format.set_num_format('_-"S$"* #,##0_-;-"S$"* #,##0_-;_-"S$"* "-"_-;_-@')

            shortfall_greater_format = workbook.add_format()
            shortfall_greater_format.set_bold()
            shortfall_greater_format.set_align('center')
            shortfall_greater_format.set_align('vcenter')
            shortfall_greater_format.set_text_wrap()
            shortfall_greater_format.set_font_size(11)
            shortfall_greater_format.set_bg_color('#E4EDDD')
            shortfall_greater_format.set_num_format('_-"S$"* #,##0_-;-"S$"* #,##0_-;_-"S$"* "-"_-;_-@')



            period_from = wizard.start_date.strftime('%d/%m/%Y')
            period_to = wizard.end_date.strftime('%d/%m/%Y')

            month_txt = f'Period: {period_from} - {period_to}'

            row = 0
            column = 0

            company = self.env.company
            details = f"Sales Team Report - ({month_txt})"
            if company.xf_report_xlsx_header and company.xf_soa_report_xlsx_details:
                sheet.merge_range('A1:I1', company.xf_report_xlsx_header, title1)
            else:
                sheet.merge_range('A1:I1', 'XING TEK FLOORING PTE LTD', title1)

            sheet.merge_range('A2:I2', details, title1)

            row += 3

            sheet.write(row, column, stary_year, plain_text_format)

            max_column_sales_team_a = xlsxwriter.utility.xl_col_to_name(len(sales_team_a_members.ids) + 1)
            start_column_after_sales_team_a = xlsxwriter.utility.xl_col_to_name((len(sales_team_a_members.ids)) + 2)
            max_column_sales_team_b = xlsxwriter.utility.xl_col_to_name((len(sales_team_a_members.ids) + len(sales_team_b_members.ids)) + 2)
            sheet.merge_range(f"B4:{max_column_sales_team_a}4", 'SALES TEAM A', sales_team_a_title)
            sheet.merge_range(f"{(start_column_after_sales_team_a)}4:{(max_column_sales_team_b)}4", 'SALES TEAM B', sales_team_b_title)
            row += 1

            sheet.write(row, 0, start_month_name, plain_text_format)

            sales_team_a_column_head = 1
            for sales_team_a_member in sales_team_a_members:
                sheet.write(row, sales_team_a_column_head, sales_team_a_member.name, sales_team_a_member_format)
                sales_team_a_column_head += 1

            sheet.write(row, sales_team_a_column_head, 'Total', sales_team_a_total_format)

            sales_team_b_column_head = sales_team_a_column_head + 1

            for sales_team_b_member in sales_team_b_members:
                sheet.write(row, sales_team_b_column_head, sales_team_b_member.name, sales_team_b_member_format)
                sales_team_b_column_head += 1

            sheet.write(row, sales_team_b_column_head, 'Total', sales_team_b_total_format)
            sales_team_b_column_head += 1
            sheet.merge_range(f"{xlsxwriter.utility.xl_col_to_name(sales_team_b_column_head)}{row}:{xlsxwriter.utility.xl_col_to_name(sales_team_b_column_head)}{row+1}", 'Grand Total', grand_total_format)

            row += 1

            
            team_member_accumulative = dict()
            sales_team_a_total = 0
            sales_team_b_total = 0
            grand_total = 0
            for date in daterange(start_date, end_date):
                sheet.write(row, 0, date.strftime('%d/%m/%Y'), plain_text_format_without_border)

                day_name = date.strftime('%A')


                # if day_name == 'Sunday':
                #     # Merge member team a
                #     sheet.merge_range(f"B{row+1}:{max_column_sales_team_a}{row+1}", 'Sunday', plain_text_format_without_border)
                #     # Merge member team b
                #     sheet.merge_range(f"{start_column_after_sales_team_a}{row+1}:{max_column_sales_team_b}{row+1}", 'Sunday', plain_text_format_without_border)
                #     continue
                sales_team_a_column = 1
                team_a_current_date_total = 0
                team_b_current_date_total = 0
                grand_total_current_date_total = 0
                for sales_team_a_member in sales_team_a_members:
                    sale_order_ids = self.env['sale.order'].search([
                        ('user_id', '=', sales_team_a_member.id),
                        ('state', '=', 'sale'),
                        ('date_order', '<=', date.strftime('%Y-%m-%d 23:59:59')),
                        ('date_order', '>=', date.strftime('%Y-%m-%d 00:00:00')),
                    ])

                    amount_total = sum(sale_order_ids.mapped('amount_total'))

                    if amount_total > 0:
                        if sales_team_a_member.id in team_member_accumulative:
                            team_member_accumulative[sales_team_a_member.id] += amount_total
                        else:
                            team_member_accumulative[sales_team_a_member.id] = amount_total

                        grand_total += amount_total
                        sales_team_a_total += amount_total
                        team_a_current_date_total += amount_total
                        grand_total_current_date_total += amount_total
                    
                        sheet.write(row, sales_team_a_column, team_member_accumulative[sales_team_a_member.id], plain_text_format_without_border_currency)
                    else:
                        sheet.write(row, sales_team_a_column, 0, plain_text_format_without_border_currency)

                    sales_team_a_column += 1

                if team_a_current_date_total > 0:
                    sheet.write(row, sales_team_a_column, sales_team_a_total, sales_team_a_total_value)
                else:
                    sheet.write(row, sales_team_a_column, 0, sales_team_a_total_value)
                
                sales_team_b_column = sales_team_a_column + 1
                
                for sales_team_b_member in sales_team_b_members:
                    sale_order_ids = self.env['sale.order'].search([
                        ('user_id', '=', sales_team_b_member.id),
                        ('state', '=', 'sale'),
                        ('date_order', '<=', date.strftime('%Y-%m-%d 23:59:59')),
                        ('date_order', '>=', date.strftime('%Y-%m-%d 00:00:00')),
                    ])

                    amount_total = sum(sale_order_ids.mapped('amount_total'))

                    if amount_total > 0:
                        if sales_team_b_member.id in team_member_accumulative:
                            team_member_accumulative[sales_team_b_member.id] += amount_total
                        else:
                            team_member_accumulative[sales_team_b_member.id] = amount_total
                        
                        grand_total += amount_total
                        sales_team_b_total += amount_total
                        team_b_current_date_total += amount_total
                        grand_total_current_date_total += amount_total
                        
                        sheet.write(row, sales_team_b_column, team_member_accumulative[sales_team_b_member.id], plain_text_format_without_border_currency)
                    else:
                        sheet.write(row, sales_team_b_column, 0, plain_text_format_without_border_currency)
                    sales_team_b_column += 1

                if team_b_current_date_total > 0:
                    sheet.write(row, sales_team_b_column, sales_team_b_total, sales_team_b_total_value)
                else:
                    sheet.write(row, sales_team_b_column, 0, sales_team_b_total_value)

                if grand_total_current_date_total > 0:
                    sheet.write(row, sales_team_b_column + 1, grand_total, grand_total_format)
                else:
                    sheet.write(row, sales_team_b_column + 1, 0, grand_total_format)

                row += 1   

            sheet.write(row, 0, 'Target', target_format)

            target_column = 1

            sales_team_a_total_target = 0
            sales_team_b_total_target = 0
            grand_total_target = 0

            for sales_team_a_member in sales_team_a_members:
                sheet.write(row, target_column, sales_team_a_member.sales_target, target_format)
                sales_team_a_total_target += sales_team_a_member.sales_target
                grand_total_target += sales_team_a_member.sales_target
                target_column += 1

            sheet.write(row, target_column, sales_team_a_total_target, target_team_a_format)
            
            for sales_team_b_member in sales_team_b_members:
                sheet.write(row, target_column + 1, sales_team_b_member.sales_target, target_format)
                sales_team_b_total_target += sales_team_b_member.sales_target
                grand_total_target += sales_team_b_member.sales_target
                target_column += 1

            sheet.write(row, target_column + 1, sales_team_b_total_target, target_team_b_format)
            sheet.write(row, target_column + 2, grand_total_target, grand_total_format)

            row += 1

            sheet.write(row, 0, 'Shortfall', shortfall_title_format)

            shortfall_column = 1
            shortfall_team_a_total = 0
            shortfall_team_b_total = 0
            shortfall_grand_total = 0
            
            for sales_team_a_member in sales_team_a_members:
                shortfall = -sales_team_a_member.sales_target + team_member_accumulative.get(sales_team_a_member.id, 0)
                if shortfall >= 0:
                    sheet.write(row, shortfall_column, shortfall, shortfall_greater_format)
                else:
                    sheet.write(row, shortfall_column, shortfall, shortfall_format)

                shortfall_team_a_total += shortfall
                shortfall_grand_total += shortfall

                shortfall_column += 1

            if shortfall_team_a_total >= 0:
                sheet.write(row, shortfall_column, shortfall_team_a_total, shortfall_greater_format)
            else:
                sheet.write(row, shortfall_column, shortfall_team_a_total, shortfall_format)

            shortfall_column += 1

            for sales_team_b_member in sales_team_b_members:
                shortfall = -sales_team_b_member.sales_target + team_member_accumulative.get(sales_team_b_member.id, 0)
                if shortfall >= 0:
                    sheet.write(row, shortfall_column, shortfall, shortfall_greater_format)
                else:
                    sheet.write(row, shortfall_column, shortfall, shortfall_format)

                shortfall_team_b_total += shortfall
                shortfall_grand_total += shortfall

                shortfall_column += 1

            if shortfall_team_b_total >= 0:
                sheet.write(row, shortfall_column, shortfall_team_b_total, shortfall_greater_format)
            else:
                sheet.write(row, shortfall_column, shortfall_team_b_total, shortfall_format)

            shortfall_column += 1

            if shortfall_grand_total >= 0:
                sheet.write(row, shortfall_column, shortfall_grand_total, shortfall_greater_format)
            else:
                sheet.write(row, shortfall_column, shortfall_grand_total, shortfall_format)


                

            
                