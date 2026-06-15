from odoo import api, models, fields, _
from odoo.exceptions import UserError
from datetime import date, timedelta, datetime


class AccountChangeLockDate(models.TransientModel):
    """
    This wizard is used to change the lock date
    """
    _inherit = 'account.change.lock.date'

    special_lock_date = fields.Date('Special Lock Date')

    @api.model
    def default_get(self, fields):
        result = super(AccountChangeLockDate, self).default_get(fields)
        if not self.env.company.special_lock_date:
            first_day_of_current_month = date.today().replace(day=1)
            last_day_of_previous_month = first_day_of_current_month - timedelta(days=1)
            result.update({'special_lock_date': last_day_of_previous_month})
        else:
            result.update({'special_lock_date': self.env.company.special_lock_date})
        return result

    def change_lock_date(self):
        if self.user_has_groups('account.group_account_manager'):
            if any(
                    lock_date > fields.Date.context_today(self)
                    for lock_date in (
                            self.fiscalyear_lock_date,
                            self.tax_lock_date,
                    )
                    if lock_date
            ):
                raise UserError(_('You cannot set a lock date in the future.'))
            self.env.company.sudo().write({
                'period_lock_date': self.period_lock_date,
                'fiscalyear_lock_date': self.fiscalyear_lock_date,
                'tax_lock_date': self.tax_lock_date,
                'special_lock_date': self.special_lock_date,
            })
        else:
            raise UserError(_('Only Billing Administrators are allowed to change lock dates!'))
        return {'type': 'ir.actions.act_window_close'}
