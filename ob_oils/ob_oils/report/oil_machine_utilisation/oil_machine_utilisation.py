# Copyright (c) 2026, vishnu and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import date_diff, flt, getdate


def execute(filters=None):
	"""Return workstation running hours, downtime, and utilisation metrics."""
	filters = filters or {}
	columns = get_columns()
	data = get_data(filters)
	chart = get_chart(data)
	return columns, data, None, chart


def get_columns():
	return [
		{"label": _("Workstation"), "fieldname": "workstation", "fieldtype": "Link", "options": "Workstation", "width": 170},
		{"label": _("Job Cards"), "fieldname": "job_cards", "fieldtype": "Int", "width": 90},
		{"label": _("Planned Hrs"), "fieldname": "planned_hours", "fieldtype": "Float", "precision": 2, "width": 105},
		{"label": _("Running Hrs"), "fieldname": "running_hours", "fieldtype": "Float", "precision": 2, "width": 105},
		{"label": _("Downtime Hrs"), "fieldname": "downtime_hours", "fieldtype": "Float", "precision": 2, "width": 110},
		{"label": _("Shift Capacity Hrs"), "fieldname": "capacity_hours", "fieldtype": "Float", "precision": 2, "width": 130},
		{"label": _("Run vs Total %"), "fieldname": "run_share_pct", "fieldtype": "Percent", "width": 115},
		{"label": _("Capacity Utilisation %"), "fieldname": "utilisation_pct", "fieldtype": "Percent", "width": 145},
		{"label": _("Operating Cost"), "fieldname": "operating_cost", "fieldtype": "Currency", "width": 120},
	]


def get_data(filters):
	ws_filters = {}
	if filters.get("workstation"):
		ws_filters["name"] = filters["workstation"]

	workstations = frappe.get_all(
		"Workstation",
		filters=ws_filters,
		fields=["name", "production_capacity", "hour_rate"],
		order_by="name asc",
	)
	if not workstations:
		return []

	jc_map = _get_job_card_stats(filters)
	dt_map = _get_downtime_stats(filters)
	days = _window_days(filters)

	rows = []
	for ws in workstations:
		name = ws.name
		jc = jc_map.get(name, {})
		downtime_mins = flt(dt_map.get(name))
		running_hours = flt(jc.get("running_mins")) / 60.0
		planned_hours = flt(jc.get("planned_mins")) / 60.0
		downtime_hours = downtime_mins / 60.0
		capacity = max(flt(ws.production_capacity or 1), 1.0)
		capacity_hours = flt(days * 8.0 * capacity, 2)
		active_total = running_hours + downtime_hours
		run_share_pct = flt((running_hours / active_total) * 100.0, 2) if active_total > 0 else 0.0
		utilisation_pct = flt((running_hours / capacity_hours) * 100.0, 2) if capacity_hours > 0 else 0.0

		rows.append({
			"workstation": name,
			"job_cards": int(jc.get("count") or 0),
			"planned_hours": flt(planned_hours, 2),
			"running_hours": flt(running_hours, 2),
			"downtime_hours": flt(downtime_hours, 2),
			"capacity_hours": capacity_hours,
			"run_share_pct": run_share_pct,
			"utilisation_pct": utilisation_pct,
			"operating_cost": flt(running_hours * flt(ws.hour_rate), 2),
		})
	return rows


def _window_days(filters):
	if filters.get("from_date") and filters.get("to_date"):
		return max(date_diff(getdate(filters["to_date"]), getdate(filters["from_date"])) + 1, 1)
	return 1


def _get_job_card_stats(filters):
	conditions = ["docstatus = 1"]
	params = {}
	if filters.get("company"):
		conditions.append("company = %(company)s")
		params["company"] = filters["company"]
	if filters.get("workstation"):
		conditions.append("workstation = %(workstation)s")
		params["workstation"] = filters["workstation"]
	if filters.get("from_date"):
		conditions.append("posting_date >= %(from_date)s")
		params["from_date"] = filters["from_date"]
	if filters.get("to_date"):
		conditions.append("posting_date <= %(to_date)s")
		params["to_date"] = filters["to_date"]

	rows = frappe.db.sql(
		f"""
		SELECT
			workstation,
			COUNT(*) AS jc_count,
			COALESCE(SUM(total_time_in_mins), 0) AS running_mins,
			COALESCE(SUM(time_required), 0) AS planned_mins
		FROM `tabJob Card`
		WHERE {' AND '.join(conditions)}
		GROUP BY workstation
		""",
		params,
		as_dict=True,
	)
	return {
		r.workstation: {
			"count": r.jc_count,
			"running_mins": r.running_mins,
			"planned_mins": r.planned_mins,
		}
		for r in rows if r.workstation
	}


def _get_downtime_stats(filters):
	conditions = ["docstatus < 2"]
	params = {}
	if filters.get("workstation"):
		conditions.append("workstation = %(workstation)s")
		params["workstation"] = filters["workstation"]
	if filters.get("from_date"):
		conditions.append("DATE(from_time) >= %(from_date)s")
		params["from_date"] = filters["from_date"]
	if filters.get("to_date"):
		conditions.append("DATE(from_time) <= %(to_date)s")
		params["to_date"] = filters["to_date"]

	rows = frappe.db.sql(
		f"""
		SELECT workstation, COALESCE(SUM(downtime), 0) AS downtime_mins
		FROM `tabDowntime Entry`
		WHERE {' AND '.join(conditions)}
		GROUP BY workstation
		""",
		params,
		as_dict=True,
	)
	return {r.workstation: flt(r.downtime_mins) for r in rows if r.workstation}


def get_chart(data):
	if not data:
		return None
	return {
		"data": {
			"labels": [r["workstation"] for r in data],
			"datasets": [
				{"name": _("Running Hrs"), "values": [flt(r["running_hours"], 2) for r in data]},
				{"name": _("Downtime Hrs"), "values": [flt(r["downtime_hours"], 2) for r in data]},
			],
		},
		"type": "bar",
		"colors": ["#16a34a", "#dc2626"],
	}
