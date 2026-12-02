from django.contrib import admin

from .models import EmployeePay, PayHead, PayrollRun, PayScale, Payslip

admin.site.register([PayHead, PayScale, EmployeePay, PayrollRun, Payslip])
