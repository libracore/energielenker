# -*- coding: utf-8 -*-
# Copyright (c) 2026, libracore and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
import six
import json
from six import BytesIO
import openpyxl
from openpyxl.styles import Font
from openpyxl.cell import WriteOnlyCell
from io import BytesIO
from datetime import datetime
from frappe.utils import cint

@frappe.whitelist()
def get_data(suchparameter, exportieren=False):
    if isinstance(suchparameter, six.string_types):
        suchparameter = json.loads(suchparameter)
    
    if not exportieren:
        # show data
        data = get_datas(suchparameter)
        if data:
            if suchparameter["ansicht_auswahl"] == 'SalesHeader':
                return frappe.render_template('templates/d365_export/d365_exp_salesheader.html', {'invoices': data})
            else:
                return frappe.render_template('templates/d365_export/d365_exp_salesline.html', {'invoices': data})
        else:
            return False
    else:
        if exist_d365export_folder():
            # SalesHeader
            suchparameter["ansicht_auswahl"] = 'SalesHeader'
            salesheader_raw_data = get_datas(suchparameter)
            salesheader_data = [["Quellsystem","Mandant","Dokumentennummer","Dokumentendatum","Kundennummer","Fälligkeitsdatum","Zahlungsbedingung","Zahlungsmethode","Skontobedingung","Rechnungsnummer","Rechnungstyp", "Beschreibung", "Kontotyp", "Währung","Betrag brutto", "Betrag netto", "Steuerbetrag", "Buchungsdatum"]]
            
            for sinv in salesheader_raw_data:
                data = []
                data.append("ERPNext")
                data.append("212")
                data.append("")
                data.append(frappe.utils.get_datetime(sinv["rechnungsdatum"]))
                data.append(sinv["d365_cust_no"])
                data.append(frappe.utils.get_datetime(sinv["due_date"]))
                data.append(sinv["payment_term"])
                data.append("UEW")
                if sinv["cash_discount"] == 0 or sinv["cash_discount"] == "0":
                    sinv["cash_discount"] = ""
                data.append(sinv["cash_discount"])
                data.append(sinv["sinv"])
                data.append(sinv["type"])
                data.append(sinv["buchungsbeschreibung"])
                data.append("Debitor")
                data.append("EUR")
                data.append(sinv["rounded_total"])
                data.append(sinv["net_total"])
                data.append(sinv["total_taxes_and_charges"])
                data.append(frappe.utils.get_datetime(sinv["leistungsdatum"]) if sinv["leistungsdatum"] else "")
                salesheader_data.append(data)
            # SalesLine
            suchparameter["ansicht_auswahl"] = 'SalesLine'
            salesline_raw_data = get_datas(suchparameter)
            salesline_data = [["Rechnungsnummer","Positionsnummer","Gesamtbetrag brutto","Gesamtbetrag netto","Steuerbetrag","Menge","Beschreibung","Sachkonto","Mehrwertsteuerschlüssel","Steuerart","Kostenstelle","Erlösart","Kostenträger","Kostenträger Bezeichnung"]]
            for _salesline_data in salesline_raw_data:
                salesline_data.append(_salesline_data)
            xlsx_file = make_d365_xlsx(salesheader_data, salesline_data)
            file_data = xlsx_file.getvalue()
            
            _file = frappe.get_doc({
            "doctype": "File",
            "file_name": "{title}_{date_von}_{date_bis}.xlsx".format(date_von=suchparameter["date_von"], date_bis=suchparameter["date_bis"], title='SalesHeader_d365_'),
            "folder": "Home/D365Export",
            "is_private": 1,
            "content": file_data})
            _file.save()
            
            for sinv in salesheader_raw_data:
                mark_as_exportet = frappe.db.sql("""UPDATE `tabSales Invoice` SET `rechnung_nach_d365_exportiert` = 1 WHERE `name` = '{sinv}'""".format(sinv=sinv["sinv"]), as_list=True)
            
            return True
    # fallback
    return False

def exist_d365export_folder():
    exist = frappe.db.sql("""SELECT COUNT(`name`) AS `qty` FROM `tabFile` WHERE `name` = 'Home/D365Export' AND `is_folder` = 1""", as_dict=True)
    if exist[0].qty != 1:
        new_folder = frappe.get_doc({
            "doctype": "File",
            "file_name": "d365Export",
            "folder": "Home",
            "is_folder": 1
        })
        new_folder.insert()
        frappe.db.commit()
    return True
        
        
def make_d365_xlsx(salesheader_data, salesline_data):
    for sinv in salesheader_data:
        if sinv[9] != 'Externe Belegnummer':
            update_export_cb = frappe.db.sql("""UPDATE `tabSales Invoice` SET `rechnung_nach_d365_exportiert` = 1 WHERE `name` = '{sinv}'""".format(sinv=sinv[9]), as_list=True)
    
    wb = openpyxl.Workbook(write_only=True)
    
    # SalesHeader
    ws = wb.create_sheet('Kopf', 0)

    for row in salesheader_data:
        clean_row = []
        for item in row:
            cell = WriteOnlyCell(ws, value=item)
            cell.font = Font(name='Calibri', bold=False)
            
            # Feldtyp / Zahlenformat setzen
            if isinstance(item, datetime):
                cell.number_format = 'DD.MM.YYYY'      # Datum
            elif isinstance(item, (int, float)):
                cell.number_format = '0.00'             # Standard / Zahl
            else:
                cell.number_format = '@'                # Text
            
            clean_row.append(cell)
        ws.append(clean_row)
        
    # SalesLine
    ws = wb.create_sheet('Zeile', 1)
    row1 = ws.row_dimensions[1]
    row1.font = Font(name='Calibri',bold=False)
    for row in salesline_data:
        clean_row = []
        for item in row:
            cell = WriteOnlyCell(ws, value=item)
            cell.font = Font(name='Calibri', bold=False)
            
            # Feldtyp / Zahlenformat setzen
            if isinstance(item, datetime):
                cell.number_format = 'DD.MM.YYYY'
            elif isinstance(item, (float)):
                cell.number_format = '0.00'
            elif isinstance(item, (int)):
                cell.number_format = '0' 
            else:
                cell.number_format = '@'
            clean_row.append(cell)

        ws.append(clean_row)

    xlsx_file = BytesIO()
    wb.save(xlsx_file)
    return xlsx_file

def get_datas(suchparameter):
    if suchparameter["ansicht_auswahl"] == 'SalesHeader':
        return _get_salesheader_datas(suchparameter)
    else:
        return _get_salesline_datas(suchparameter)

def _get_salesheader_datas(suchparameter):
    # SalesHeader
    sinvs = frappe.db.sql("""SELECT `name`, `customer`, `posting_date`, `due_date`, `billing_type`, `project`, `cost_center`, `payment_terms_template`, `rounded_total`, `net_total`, `total_taxes_and_charges`, `leistungsdatum` FROM `tabSales Invoice` WHERE `posting_date` BETWEEN '{date_von}' AND '{date_bis}' AND `docstatus` = 1 AND `rechnung_nach_d365_exportiert` != 1""".format(date_von=suchparameter["date_von"], date_bis=suchparameter["date_bis"]), as_dict=True)
    datas = []
    
    for sinv in sinvs:
        #Get Totals from SR
        rounded_total = sinv.get('rounded_total')
        net_total = round(sinv.get('net_total'), 2)
        total_taxes_and_charges = round(sinv.get('total_taxes_and_charges'), 2)
        cost_center = frappe.get_doc("Cost Center", sinv.cost_center)
        if sinv.project:
            projekt = frappe.get_doc("Project", sinv.project)
            projektnummer_rhapsody = projekt.projektnummer_rhapsody
            contract_type = projekt.contract_type
            if contract_type == 'Werkvertrag':
                contract_type = 'WV'
            else:
                contract_type = 'DV'
            projektnummer = str(int(str(projekt.name).replace("P", "")))
        else:
            projekt = False
            projektnummer_rhapsody = False
            contract_type = 'DV'
            projektnummer = False
        
        d365_cust_no = frappe.get_doc("Customer", sinv.customer).navision_nr
        
        buchungsbeschreibung = ''
        if sinv.billing_type == 'Rechnung':
            buchungsbeschreibung += sinv.billing_type + " " + contract_type
        else:
            if sinv.billing_type == 'Teilrechnung':
                xte_rechnung = frappe.db.sql("""SELECT `idx` FROM `tabSales Order Anzahlung` WHERE `sales_invoice` = '{sinv}'""".format(sinv=sinv.name), as_dict=True)
                if len(xte_rechnung) > 0:
                    buchungsbeschreibung += '{xte_rechnung}.'.format(xte_rechnung=xte_rechnung[0].idx)
                buchungsbeschreibung += " TR"
            if sinv.billing_type == 'Schlussrechnung':
                buchungsbeschreibung += "SR"
                #recalculate totals - remove TR Amount from SR Amount
                #Get Sales Order
                sinv_doc = frappe.get_doc("Sales Invoice", sinv.name)
                sales_order = frappe.get_doc("Sales Order", sinv_doc.items[0].sales_order)
                #Remove TR Values from SR Totals
                if len(sales_order.billing_overview) > 1:
                    for teilrechnung in sales_order.billing_overview:
                        if teilrechnung.sales_invoice != sinv.name:
                            tr_sales_invoice = frappe.get_doc("Sales Invoice", teilrechnung.sales_invoice)
                            rounded_total -= tr_sales_invoice.get('rounded_total')
                            net_total -= tr_sales_invoice.get('net_total')
                            total_taxes_and_charges -= tr_sales_invoice.get('total_taxes_and_charges')
            if projekt:
                buchungsbeschreibung += " zu P{projektnummer}".format(projektnummer=projektnummer)
                if projektnummer_rhapsody:
                    buchungsbeschreibung += " RhNr. {projektnummer_rhapsody}".format(projektnummer_rhapsody=projektnummer_rhapsody)
        
        payment_term = None
        cash_discount = None
        if sinv.payment_terms_template:
            payment_terms_mapping = frappe.db.sql("""SELECT `d365_payment_term`, `d365_cash_discount` FROM `tabenergielenker Settings D365 Mapping` WHERE `payment_terms_template` = %(payment_terms)s;""", {'payment_terms': sinv.payment_terms_template}, as_dict=True)
            if len(payment_terms_mapping) > 0:
                payment_term = payment_terms_mapping[0].get('d365_payment_term')
                cash_discount = payment_terms_mapping[0].get('d365_cash_discount')
        
        data = {
            'sinv': sinv.name,
            'd365_cust_no': d365_cust_no,
            'rechnungsdatum': sinv.posting_date,
            'due_date': sinv.due_date,
            'rounded_total': rounded_total,
            'net_total': net_total,
            'total_taxes_and_charges': total_taxes_and_charges,
            'leistungsdatum': sinv.get('leistungsdatum') or sinv.get('posting_date'),
            'payment_term': payment_term,
            'cash_discount': cash_discount,
            'buchungsbeschreibung': buchungsbeschreibung,
            'type': sinv.get('billing_type')
        }
        
        datas.append(data)
        
    if len(datas) > 0:
        return datas
    else:
        return False

def _get_salesline_datas(suchparameter):
    # SalesLine
    invoices = _get_salesheader_datas(suchparameter)
    datas = []
    for _sinv in invoices:
        sinv = frappe.get_doc("Sales Invoice", _sinv["sinv"])
        if sinv.billing_type == 'Rechnung':
            loop = 0
            added_vat = 0
            for lineitem in sinv.items:
                if not lineitem.get('amount') == 0:
                    data = []
                    #Rechnungsnummer
                    data.append(_sinv.get('sinv'))
                    #Positionsnummer
                    data.append(lineitem.get('idx'))
                    #Get Discount percentage
                    if sinv.additional_discount_percentage > 0:
                        discount_percentage = sinv.additional_discount_percentage
                    elif sinv.discount_amount > 0:
                        discount_percentage = sinv.discount_amount / sinv.total * 100
                    else:
                        discount_percentage = 0
                    #Calculate Line Prices
                    net_amount = lineitem.get('amount') * (1-(discount_percentage/100))
                    if lineitem.idx == len(sinv.items):
                        vat = round(sinv.get('total_taxes_and_charges'), 2) - added_vat
                        gross_amount = net_amount + vat
                    else:
                        if len(sinv.taxes) > 0:
                            gross_amount = net_amount*(1+(sinv.taxes[0].rate/100))
                        else:
                            gross_amount = net_amount
                        vat = gross_amount - net_amount
                        added_vat += round(vat, 2)
                    #Gesamtbetrag brutto
                    data.append(round(gross_amount, 2))
                    #Gesamtbetrag netto
                    data.append(round(net_amount, 2))
                    #Steuerbetrag -> If it is the last Pos. of the Invoice, make sure that rounding differences are covered
                    data.append(round(vat, 2))
                    #Menge
                    if lineitem.get('qty').is_integer():
                        data.append(cint(lineitem.get('qty')))
                    else:
                        data.append(lineitem.get('qty'))
                    #Beschreibung
                    data.append(lineitem.get('item_name')[:50])
                    #Sachkonto
                    data.append(sinv.get('navision_kontonummer') or "")
                    #Mehrwertsteuerschlüssel
                    if len(sinv.taxes) > 0:
                        data.append(sinv.taxes[0].rate)
                    else:
                        data.append("")
                    #Steuerart
                    is_support = frappe.get_value("Item", lineitem.get('item_code'), "is_support")
                    if is_support:
                        steuerart = "Dienstleistung"
                    else:
                        steuerart = "Ware"
                    data.append(steuerart)
                    #Kostenstelle
                    data.append(lineitem.get('revenue_kst_code') or "")
                    #Erlösart
                    data.append(lineitem.get('revenue_number') or "")
                    #Kostenträger
                    data.append(sinv.get('project') or "212_9999")
                    #Kostenträger Bezeichnung
                    project_name = get_project_name(sinv.get('project'))
                    data.append(project_name)
                    datas.append(data)
        if sinv.billing_type == 'Teilrechnung':
            data = []
            #Rechnungsnummer
            data.append(sinv.get('name'))
            #Positionsnummer
            data.append(1)
            #Gesamtbetrag brutto
            data.append(round(sinv.get('rounded_total'), 2))
            #Gesamtbetrag netto
            data.append(round(sinv.get('net_total'), 2))
            #Steuerbetrag
            data.append(round(sinv.get('total_taxes_and_charges'), 2))
            #Menge
            data.append(1)
            #Beschreibung
            data.append(_sinv["buchungsbeschreibung"])
            #Sachkonto
            data.append("17200")
            # ~ data.append("{0} {1}".format(sinv.get('navision_kontonummer'), sinv.get('navision_konto')))
            #Mehrwertsteuerschlüssel
            if len(sinv.taxes) > 0:
                data.append(sinv.taxes[0].rate)
            else:
                data.append("")
            #Steuerart
            data.append("Anzahlung")
            #Kostenstelle
            data.append("9999")
            #Erlösart
            data.append("5005")
            #Kostenträger
            data.append(sinv.get('project') or "212_9999")
            #Kostenträger Bezeichnung
            project_name = get_project_name(sinv.get('project'))
            data.append(project_name)
            datas.append(data)
        if sinv.billing_type == 'Schlussrechnung':
            loop = 0
            added_vat = 0
            for lineitem in sinv.items:
                if not lineitem.get('amount') == 0:
                    data = []
                    #Rechnungsnummer
                    data.append(_sinv.get('sinv'))
                    #Positionsnummer
                    data.append(lineitem.get('idx'))
                    #Get Discount percentage
                    if sinv.additional_discount_percentage > 0:
                        discount_percentage = sinv.additional_discount_percentage
                    elif sinv.discount_amount > 0:
                        discount_percentage = sinv.discount_amount / sinv.total * 100
                    else:
                        discount_percentage = 0
                    #Calculate Line Prices
                    net_amount = lineitem.get('amount') * (1-(discount_percentage/100))
                    if lineitem.idx == len(sinv.items):
                        vat = round(sinv.get('total_taxes_and_charges'), 2) - added_vat
                        gross_amount = net_amount + vat
                    else:
                        if len(sinv.taxes) > 0:
                            gross_amount = net_amount*(1+(sinv.taxes[0].rate/100))
                        else:
                            gross_amount = net_amount
                        vat = gross_amount - net_amount
                        added_vat += round(vat, 2)
                    #Gesamtbetrag brutto
                    data.append(round(gross_amount, 2))
                    #Gesamtbetrag netto
                    data.append(round(net_amount, 2))
                    #Steuerbetrag
                    data.append(round(vat, 2))
                    #Menge
                    if lineitem.get('qty').is_integer():
                        data.append(cint(lineitem.get('qty')))
                    else:
                        data.append(lineitem.get('qty'))
                    #Beschreibung
                    data.append(lineitem.get('item_name')[:50])
                    #Sachkonto
                    data.append(sinv.get('navision_kontonummer') or "")
                    #Mehrwertsteuerschlüssel
                    if len(sinv.taxes) > 0:
                        data.append(sinv.taxes[0].rate)
                    else:
                        data.append("")
                    #Steuerart
                    is_support = frappe.get_value("Item", lineitem.get('item_code'), "is_support")
                    if is_support:
                        steuerart = "Dienstleistung"
                    else:
                        steuerart = "Ware"
                    data.append(steuerart)
                    #Kostenstelle
                    data.append(lineitem.get('revenue_kst_code') or "")
                    #Erlösart
                    data.append(lineitem.get('revenue_number') or "")
                    #Kostenträger
                    data.append(sinv.get('project') or "212_9999")
                    #Kostenträger Bezeichnung
                    project_name = get_project_name(sinv.get('project'))
                    data.append(project_name)
                    datas.append(data)
            sales_order = frappe.get_doc("Sales Order", sinv.items[0].sales_order)
            for teilrechnung in sales_order.billing_overview:
                if teilrechnung.sales_invoice != sinv.name:
                    _teilrechnung = frappe.get_doc("Sales Invoice", teilrechnung.sales_invoice)
                    projekt_zusatz = ''
                    if sales_order.project:
                        projekt = frappe.get_doc("Project", sales_order.project)
                        projektnummer = str(int(str(projekt.name).replace("P", "")))
                        projektnummer_rhapsody = projekt.projektnummer_rhapsody
                        projekt_zusatz += " zu P{projektnummer}".format(projektnummer=projektnummer)
                        if projektnummer_rhapsody:
                            projekt_zusatz += " RhNr. {projektnummer_rhapsody}".format(projektnummer_rhapsody=projektnummer_rhapsody)
                    data = []
                    #Rechnungsnummer
                    data.append(_sinv.get('sinv'))
                    #Positionsnummer
                    data.append(1)
                    #Gesamtbetrag brutto
                    data.append(round(_teilrechnung.get('rounded_total') * -1, 2))
                    #Gesamtbetrag netto
                    data.append(round(_teilrechnung.get('net_total') * -1, 2))
                    #Steuerbetrag
                    data.append(round(_teilrechnung.get('total_taxes_and_charges') * -1, 2))
                    #Menge
                    data.append(-1)
                    #Beschreibung
                    if not teilrechnung.invoice_rhapsody:
                        data.append(str(teilrechnung.idx) + ". TR " + teilrechnung.sales_invoice + projekt_zusatz)
                    else:
                        data.append(str(teilrechnung.idx) + ". TR " + teilrechnung.invoice_rhapsody + projekt_zusatz)
                    #Sachkonto
                    data.append("17200")
                    # ~ data.append("{0} {1}".format(_teilrechnung.get('navision_kontonummer'), _teilrechnung.get('navision_konto')))
                    #Mehrwertsteuerschlüssel
                    if len(sinv.taxes) > 0:
                        data.append(sinv.taxes[0].rate)
                    else:
                        data.append("")
                    #Steuerart
                    data.append("Ware")
                    #Kostenstelle
                    data.append("9999")
                    #Erlösart
                    data.append("5005")
                    #Kostenträger
                    data.append(_teilrechnung.get('project') or "212_9999")
                    #Kostenträger Bezeichnung
                    project_name = get_project_name(_teilrechnung.get('project'))
                    data.append(project_name)
                    datas.append(data)
    
    if len(datas) > 0:
        return datas
    else:
        return False

def get_customer_territory(customer):
    territory = "INL"
    data = frappe.db.sql("""SELECT
                                `tabTerritory`.`eu_territory` AS `eu_territory`
                            FROM
                                `tabTerritory`
                            LEFT JOIN
                                `tabCustomer` ON `tabCustomer`.`territory` = `tabTerritory`.`name`
                            WHERE
                                `tabCustomer`.`name` = '{cust}'""".format(cust=customer), as_dict=True)
    if len(data) > 0:
        if data[0].eu_territory:
            territory = "EU"
            
    return territory

def get_project_name(project):
    """
    Function to safely retrieve a project name or fall back to dummy
    """
    if project and frappe.db.exists("Project", project):
        project_name = frappe.get_value("Project", project, "project_name")
    else:
        project_name = "Dummy solutions"
    return project_name
