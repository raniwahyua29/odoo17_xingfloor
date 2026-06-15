import ast
import logging
import uuid
import urllib.request
import os
from collections import defaultdict
from dateutil.relativedelta import relativedelta
from markupsafe import Markup

import base64
from odoo import api, fields, models, tools, _
from odoo.addons.http_routing.models.ir_http import slug, unslug
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.osv import expression
from odoo.tools import is_html_empty
from datetime import datetime, timedelta, date

class XingfloorProjectTaskMaterial(models.Model):
  _name = 'xingfloor.project.task.material'
  _description = 'Xingfloor Project Task Materials'
  _inherit = ['mail.thread', 'mail.activity.mixin']

  name = fields.Text("Description")
  project_task_id = fields.Many2one('project.task', string='Project Task', tracking=True)
  product_id = fields.Many2one("product.product", string="Product", tracking=True, store=True)
  product_tmpl_id = fields.Many2one("product.template", string="Product Template", tracking=True)
  product_uom_category_id = fields.Many2one(related='product_id.uom_id.category_id', depends=['product_id'])
  product_uom_qty = fields.Many2one("uom.uom", string="Unit Of Measures", tracking=True)
  sqft = fields.Float(string="Sqft", tracking=True)
  quantity = fields.Float(string="Quantity", tracking=True, compute="_compute_quanitty", store=True)
  is_self_collect = fields.Boolean('Is Self Collect')
  used_qty = fields.Float('Used Qty', compute='_compute_used_qty', store=True)
  return_balance_date = fields.Datetime('Return Balance Date')
  return_ids = fields.Many2many('stock.picking', 'xf_projct_material_picking_rel','xf_projct_material_id', 'picking_id', string="Return Ref")
  installation_type_id = fields.Many2one('xf.installation.type', 'Installation Type')
  area = fields.Char('Area')
  line_reason = fields.Text('Reason')
  categ_id = fields.Many2one('product.category', string="Product Category", related="product_id.categ_id")
  material_usage_ids = fields.One2many('xingfloor.material.usage', 'project_task_material_id', string='Material Usage')
  sale_line_id = fields.Many2one('sale.order.line', 'Sale Line Ref')
  supply_install_id = fields.Many2one('xf.supply.and.installation.type', 'Service', compute="_compute_supply_install", store=True)
  xf_material_usage_ids = fields.One2many('xingfloor.material.usage', 'project_task_material_id', string='Material Usage')
  material_usage_used_qty = fields.Float('Used Qty', compute='_compute_material_usage_used_qty', inverse='_inverse_material_usage_used_qty')
  is_can_edit_material_usage = fields.Boolean('Can Edit Material Usage', compute='_compute_is_can_edit_material_usage')
  is_local = fields.Boolean('Local', related="product_uom_category_id.is_local")

  @api.onchange('product_id')
  def onchange_product_template_id(self):
    for rec in self:
      if rec.product_id:
        rec.product_tmpl_id = rec.product_id.product_tmpl_id
      else:
        rec.product_tmpl_id = False



  def write(self, vals):
    for line in self:
      changes = []
      for field, new_value in vals.items():
        if field not in line._fields:
          continue

        old_value = line[field]
        if isinstance(old_value, (float)) or isinstance(new_value, (float)):
          old_value = "{:,.0f}".format(old_value)
          new_value = "{:,.0f}".format(new_value)
        elif line._fields[field].type in ['char', 'text', 'html']:
          old_value = old_value or ''
          new_value = new_value or ''
        elif isinstance(old_value, bool) and field != 'name':
          old_value = '✔️' if old_value else '✖️'
          new_value = '✔️' if new_value else '✖️'
        elif isinstance(old_value, (fields.Date, fields.Datetime)) and hasattr(old_value, 'strftime'):
          old_value = old_value.strftime('%d/%m/%Y')
        if isinstance(new_value, (fields.Date, fields.Datetime)) and hasattr(new_value, 'strftime'):
          new_value = new_value.strftime('%d/%m/%Y')


        if line._fields[field].type == 'many2one':
          old_value = line[field].display_name or ''
          new_value = self.env[line._fields[field].comodel_name].browse(new_value).display_name if new_value else ''

        if str(old_value) != str(new_value):
          label = line._fields[field].string or field
          if not old_value:
            old_value = 'False'
          changes.append(f"<li><b>{label}</b>: {old_value} → {new_value}</li>")

      # if changes and line.project_task_id:
      #   message = f"<p>Changes in Sales Order Line ID <b>{line.id}</b>:</p><ul>{''.join(changes)}</ul>"
      #   line.project_task_id.message_post(body=Markup(message))
    return super(XingfloorProjectTaskMaterial, self).write(vals)

  def unlink(self):
    for rec in self:
      return_balance_date = rec.return_balance_date if rec.return_balance_date else ''

      name = rec.name
      project_task_id = self.env['project.task'].browse(rec.project_task_id.id)
      if project_task_id:
        body = (
          f"<p>Task Materials deleted:<br/>"
          f"• <strong>Product:</strong> {rec.product_id.display_name}.<br/>"
          f"• <strong>Service:</strong> {rec.supply_install_id.name if rec.supply_install_id else '-'}.<br/>"
          f"• <strong>Area:</strong> {rec.area}.<br/>"
          f"• <strong>Description:</strong> {rec.name}.<br/>"
          f"• <strong>Quantity:</strong> {rec.quantity} {rec.product_uom_qty.name}.<br/>"
          f"• <strong>Used Qty:</strong> {rec.used_qty} {rec.product_uom_qty.name}.<br/>"
          f"• <strong>Sale Order Ref:</strong> {rec.sale_line_id.order_id.name}.<br/>"
          f"• <strong>Return Balance Date:</strong> {return_balance_date.strftime('%d/%m/%Y') if return_balance_date else ''}<br/>"
        )
        project_task_id.message_post(body=Markup(body))
    return super(XingfloorProjectTaskMaterial, self).unlink()


  def _compute_is_can_edit_material_usage(self):
    for rec in self:
      is_editable = rec.env.user.has_group('base.group_erp_manager')
      rec.is_can_edit_material_usage = is_editable

  def _compute_material_usage_used_qty(self):
    for rec in self:
      xf_material_usage_ids_by_user_ids = rec.xf_material_usage_ids.filtered(lambda x: x.user_id == self.env.user)

      if xf_material_usage_ids_by_user_ids:
        rec.material_usage_used_qty = xf_material_usage_ids_by_user_ids[0].used_qty
      else:
        rec.material_usage_used_qty = 0

  def _action_set_material_usage_used_qty(self, material_usage_used_qty):
    user_id = self.env.user
    material_usage_id = self.env['xingfloor.material.usage'].search([
      ('project_task_material_id', '=', self.id),
      ('user_id', '=', user_id.id)
    ], limit=1)

    if material_usage_id and material_usage_used_qty > 0 and material_usage_id.used_qty != material_usage_used_qty:
      material_usage_id.used_qty = material_usage_used_qty
    elif material_usage_id and material_usage_used_qty <= 0:
      material_usage_id.unlink()
    elif not material_usage_id and material_usage_used_qty > 0:
      if material_usage_used_qty > 0:
        self.env['xingfloor.material.usage'].create({
          'project_task_material_id': self.id,
          'user_id': user_id.id,
          'used_qty': material_usage_used_qty
        })

  def _inverse_material_usage_used_qty(self):
    for rec in self:
      rec._action_set_material_usage_used_qty(rec.material_usage_used_qty)

  def action_update_return_balance(self):
    self.ensure_one()

    if self.return_balance_date and self.return_ids:
      return_balance = self.return_ids[0]
      move = return_balance.move_ids_without_package.filtered(lambda x: x.material_line_id.id == self.id)
      if not move:
        self.project_task_id.with_context(revert=True).action_create_return_balance(self, self.project_task_id.driver_id, self.line_reason)
        # raise ValidationError("Sorry, the stock move relation not found. Please check with your administrator.")

      return_qty = self.quantity - self.used_qty
      if move.product_uom_qty == return_qty:
        raise ValidationError("Sorry, this material don't have any data to update. Please edit the use quantity first.")

      if self.used_qty > self.quantity:
        raise ValidationError("Used quantity can't bigger than quantity")

      one_day_after = self.return_balance_date + relativedelta(days=1)
      today = datetime.now()
      if today > one_day_after:
        raise ValidationError("Sorry, you cannot update return balance after 24 hours.")

  
      if move and move.picking_id.state == 'done':
        raise ValidationError("Sorry, you cannot update return that has been done.")

      move.write({'product_uom_qty': return_qty, 'prepared_qty': return_qty, 'quantity': return_qty})
      # if return_qty == 0:
      #     move_canceled = return_balance.move_ids_without_package.filtered(lambda x: x.product_uom_qty == 0)
      #     if len(move_canceled) == len(return_balance.move_ids_without_package):
      #         return_balance.action_cancel()
        

    message = 'Succesfully update return balance'
    return{
      'type': 'ir.actions.client',
      'tag' : 'display_notification',
      'params':{
        'message': message,
        'type': 'success',
        'sticky': False
      }
    }

  @api.onchange('sale_line_id')
  def onchange_sale_line(self):
    for line in self:
      if line.sale_line_id:
        line.product_id = line.sale_line_id.product_id
        line.area = line.sale_line_id.area
        line.name = line.sale_line_id.name
        line.sqft = line.sale_line_id.sqft
        line.product_uom_qty = line.sale_line_id.product_uom
        

  @api.depends('sale_line_id', 'sale_line_id.product_id', 'sale_line_id.name')
  def _compute_product(self):
    for line in self:
      if line.sale_line_id and line.sale_line_id.product_id.id != line.product_id.id:
        line.write({'product_id': line.sale_line_id.product_id.id})


  @api.depends('sale_line_id', 'sale_line_id.supply_install_id')
  def _compute_supply_install(self):
    for line in self:
      if line.sale_line_id and line.sale_line_id.supply_install_id:
        line.supply_install_id = line.sale_line_id.supply_install_id
      else:
        line.supply_install_id = False


  @api.depends('sale_line_id','sale_line_id.product_uom_qty')
  def _compute_quanitty(self):
    for material in self:
      if material.sale_line_id and material.sale_line_id.product_uom_qty:
        converted_qty = material.sale_line_id.original_quantity if material.sale_line_id.original_quantity > 0 else material.sale_line_id.product_uom_qty
        if material.sale_line_id.product_uom.uom_type != 'reference':
          uom_ref = material.sale_line_id.product_uom.category_id.uom_ids.filtered(lambda x: x.uom_type == 'reference')[:1]
          if converted_qty == 1:
            converted_qty = material.sale_line_id.product_uom._compute_quantity(converted_qty, uom_ref)
          else:
            converted_qty = round(material.sale_line_id.product_uom._compute_quantity(converted_qty, uom_ref))
        material.quantity = converted_qty
      else:
        material.quantity = 0

      # if not material.sale_line_id:
      #     material.unlink()




  @api.depends('material_usage_ids.used_qty')
  def _compute_used_qty(self):
    for rec in self:
      if rec.material_usage_ids:
        rec.used_qty = sum(rec.material_usage_ids.mapped('used_qty'))
      else:
        rec.used_qty = 0

  @api.onchange('product_id')
  def _onchange_product_id(self):
    self.name = self.product_id.name
    self.product_uom_qty = self.product_id.uom_id.id

  def _get_used_qty(self, user_id):
    material_usage_id = self.env['xingfloor.material.usage'].search([
      ('project_task_material_id', '=', self.id),
      ('user_id', '=', user_id.id)
    ], limit=1).used_qty

    if material_usage_id:
      return material_usage_id

    return 0
  
  def action_open_add_material_usage(self):
    return {
      'name': _('Add Material Usage'),
      'type': 'ir.actions.act_window',
      'res_model': 'xingfloor.project.task.material',
      'view_mode': 'form',
      'target': 'new',
      'res_id': self.id,
      'views': [(self.env.ref('xingfloor_custom.view_xf_project_task_material_usage_form').id, 'form')],
    }


class XingfloorMaterialUsage(models.Model):
  _name = 'xingfloor.material.usage'
  _description = 'Xingfloor Material Usage'
  _sql_constraints = [
  ('unique_user_material', 'unique(project_task_material_id, user_id)', 'The user can only have one material usage record per material line.'),
  ]

  project_task_material_id = fields.Many2one('xingfloor.project.task.material', string='Project Task Material', required=True)
  name = fields.Char('Description', compute='_compute_name', store=True)
  user_id = fields.Many2one('res.users', string='User', required=True, domain="[('xf_user_type_ids.type', 'in', ['installer'])]")
  used_qty = fields.Float('Used Qty', required=True, default=0)

  @api.depends('project_task_material_id', 'user_id')
  def _compute_name(self):
    for rec in self:
      rec.name = f"Usage {rec.project_task_material_id.project_task_id.name} - {rec.project_task_material_id.name} - {rec.user_id.name}"