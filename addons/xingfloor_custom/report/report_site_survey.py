from odoo import api, models

class ReportSiteSurvey(models.AbstractModel):
    _name = 'report.xingfloor_custom.report_site_survey'
    _description = 'Site Survey Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['xf.site.survey'].sudo().browse(docids)

        site_survey_ids = []

        for doc in docs:
            data = {
                'id': doc.id,
                'name': doc.name,
                'customer_id': doc.customer_id,
                'jobsite_address': doc.jobsite_address,
                'xf_contractor_id': doc.xf_contractor_id,
                'surveyor_id': doc.surveyor_id,
                'survey_date': doc.survey_date,
                'attention': doc.attention,
                'padlock_no': doc.padlock_no,
                'salesperson_id': doc.salesperson_id,
                'house_type': doc.house_type,
                'is_floor_uneven': doc.is_floor_uneven,
                'area_ids': [],
                'led_concept': doc.led_concept,
                'estimate_total_plywood_needed': doc.estimate_total_plywood_needed,
                'is_show_platform_section': doc.platform_ids,
                'platform_ids': [],
                'floor_plan_image_ids': [
                    {
                        'id': image.id,
                        'site_survey_id': image.site_survey_id.id if image.site_survey_id else False,
                        'name': image.name,
                        'image': image.image,
                    }
                    for image in doc.floor_plan_image_ids
                ]
            }

            area_ids_array = []
            
            # Iterate 3 area groups, each containing 2 areas
            area_ids = doc.area_ids
            for i in range(0, 5):
                # Skip odd indices to ensure we only process even indices
                if i > 0 and i % 2 != 0:
                    continue

                first_area_id = area_ids[i].sudo() if i < len(area_ids) else None

                area_group_ids = []

                default_area_data = {
                    'id': False,
                    'area_id': False,
                    'area_id_name': False,
                    'area_name': False,
                    'product_category_id': False,
                    'product_category_id_name': False,
                    'dismantle_vinyl': False,
                    'dismantle_skirting': False,
                    'leveling': False,
                    'is_floor_uneven': False,
                    'xf_site_survey_area_item_ids': [],
                }

                # Create 2 default area entries
                for j in range(2):
                    area_group_ids.append(default_area_data.copy())

                # If there is no first area, continue to the next iteration
                if not first_area_id:
                    area_ids_array.append(area_group_ids)
                    continue

                # Fill in the first area data
                area_group_ids[0]['id'] = first_area_id.id
                area_group_ids[0]['area_id'] = first_area_id.area_id.id if first_area_id.area_id else False
                area_group_ids[0]['area_id_name'] = first_area_id.area_id.name if first_area_id.area_id else False
                area_group_ids[0]['area_name'] = first_area_id.area_name
                area_group_ids[0]['product_category_id'] = first_area_id.product_category_id.id if first_area_id.product_category_id else False
                area_group_ids[0]['product_category_id_name'] = first_area_id.product_category_id.name if first_area_id.product_category_id else False
                area_group_ids[0]['dismantle_vinyl'] = first_area_id.dismantle_vinyl
                area_group_ids[0]['dismantle_skirting'] = first_area_id.dismantle_skirting
                area_group_ids[0]['leveling'] = first_area_id.leveling
                area_group_ids[0]['is_floor_uneven'] = first_area_id.is_floor_uneven
                area_group_ids[0]['xf_site_survey_area_item_ids'] = [
                    {
                        'id': item.id,
                        'measurement': item.measurement,
                    }
                    for item in first_area_id.xf_site_survey_area_item_ids
                ]

                second_area_id = area_ids[i + 1].sudo() if (i + 1) < len(area_ids) else None

                # If second_area_id doesn't exist, use default area data and continue to the next iteration
                if not second_area_id:
                    area_ids_array.append(area_group_ids)
                    continue

                # Fill in the second area data
                area_group_ids[1]['id'] = second_area_id.id
                area_group_ids[1]['area_id'] = second_area_id.area_id.id if second_area_id.area_id else False
                area_group_ids[1]['area_id_name'] = second_area_id.area_id.name if second_area_id.area_id else False
                area_group_ids[1]['area_name'] = second_area_id.area_name
                area_group_ids[1]['product_category_id'] = second_area_id.product_category_id.id if second_area_id.product_category_id else False
                area_group_ids[1]['product_category_id_name'] = second_area_id.product_category_id.name if second_area_id.product_category_id else False
                area_group_ids[1]['dismantle_vinyl'] = second_area_id.dismantle_vinyl
                area_group_ids[1]['dismantle_skirting'] = second_area_id.dismantle_skirting
                area_group_ids[1]['leveling'] = second_area_id.leveling
                area_group_ids[1]['is_floor_uneven'] = second_area_id.is_floor_uneven
                area_group_ids[1]['xf_site_survey_area_item_ids'] = [
                    {
                        'id': item.id,
                        'measurement': item.measurement,
                    }
                    for item in second_area_id.xf_site_survey_area_item_ids
                ]

                # Append the area_group_ids to area_ids_array
                area_ids_array.append(area_group_ids)

            data['area_ids'] = area_ids_array

            platform_ids = []

            # Iterate 5 platform entries
            for i in range(5):
                platform_data = {
                    'id': False,
                    'thickness_of_plywood': False,
                    'area': False,
                    'full_pcs': False,
                    'half_pcs': False,
                    'height': False,
                    'cut_pcs': False,
                }

                if i < len(doc.platform_ids):
                    platform = doc.platform_ids[i]
                    platform_data['id'] = platform.id
                    platform_data['thickness_of_plywood'] = platform.thickness_of_plywood
                    platform_data['area'] = platform.area
                    platform_data['full_pcs'] = platform.full_pcs
                    platform_data['half_pcs'] = platform.half_pcs
                    platform_data['height'] = platform.height
                    platform_data['cut_pcs'] = platform.cut_pcs

                platform_ids.append(platform_data)

            data['platform_ids'] = platform_ids

            site_survey_ids.append(data)

        return {
            'doc_ids': docids,
            'doc_model': 'xf.site.survey',
            'site_survey_ids': site_survey_ids,
            'data': data,
            'name': 'xf.site.survey',
        }