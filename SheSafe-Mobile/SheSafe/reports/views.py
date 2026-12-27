import mimetypes
import os

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from SheSafe.validators import (
    MAX_DESCRIPTION_LENGTH,
    MAX_LOCATION_LENGTH,
    validate_evidence_file,
    validate_incident_datetime,
)
from .models import SafetyReport


VALID_REPORT_TYPES = {code for code, _ in SafetyReport.REPORT_TYPES}


def create_report_for_user(
    user,
    report_type: str,
    incident_date_str: str,
    incident_time_str: str,
    location: str,
    description: str,
    evidence_file=None,
):
    """
    Shared validated report creation helper used by both web and mobile API.
    Returns (report_obj, error_message, status_code).
    """
    report_type = (report_type or "").strip().lower()
    if report_type not in VALID_REPORT_TYPES:
        return None, "Please select a valid report type.", 400

    location_clean = (location or "").strip()
    if not location_clean:
        return None, "Incident location is required.", 400
    if len(location_clean) > MAX_LOCATION_LENGTH:
        return None, f"Location must be {MAX_LOCATION_LENGTH} characters or fewer.", 400

    ok, parsed_date, parsed_time, dt_err = validate_incident_datetime(
        incident_date_str, incident_time_str
    )
    if not ok:
        return None, dt_err, 400

    description_clean = (description or "").strip()
    if not description_clean:
        return None, "Please describe the incident.", 400
    if len(description_clean) < 10:
        return None, "Description must be at least 10 characters long.", 400
    if len(description_clean) > MAX_DESCRIPTION_LENGTH:
        return None, f"Description must be {MAX_DESCRIPTION_LENGTH} characters or fewer.", 400

    ok, file_err = validate_evidence_file(evidence_file)
    if not ok:
        return None, file_err, 400

    original_name = ""
    file_size = None
    if evidence_file is not None:
        original_name = os.path.basename(evidence_file.name or "")[:255]
        file_size = evidence_file.size

    report = SafetyReport.objects.create(
        user=user,
        report_type=report_type,
        incident_date=parsed_date,
        incident_time=parsed_time,
        location=location_clean,
        description=description_clean,
        evidence=evidence_file,
        evidence_original_name=original_name,
        evidence_size=file_size,
    )
    return report, None, 201


@login_required
def safety_report(request):
    form_data = {}
    if request.method == "POST":
        form_data = {
            "report_type": request.POST.get("report_type", ""),
            "incident_date": request.POST.get("incident_date", ""),
            "incident_time": request.POST.get("incident_time", ""),
            "location": request.POST.get("location", ""),
            "description": request.POST.get("description", ""),
        }
        report, error, _ = create_report_for_user(
            user=request.user,
            report_type=form_data["report_type"],
            incident_date_str=form_data["incident_date"],
            incident_time_str=form_data["incident_time"],
            location=form_data["location"],
            description=form_data["description"],
            evidence_file=request.FILES.get("evidence"),
        )
        if error:
            messages.error(request, error)
        else:
            messages.success(
                request,
                f"Safety report #{report.id} has been submitted and saved securely to your account.",
            )
            return redirect("safety_report")

    reports = SafetyReport.objects.filter(user=request.user).order_by("-created_at")
    return render(
        request,
        "safety_report.html",
        {
            "reports": reports,
            "report_types": SafetyReport.REPORT_TYPES,
            "form_data": form_data,
        },
    )


@login_required
def download_report_evidence(request, report_id):
    """Owner-only protected download view for report evidence files."""
    report = get_object_or_404(SafetyReport, id=report_id, user=request.user)
    if not report.evidence:
        raise Http404("No evidence file attached to this report.")
    try:
        file_handle = report.evidence.open("rb")
    except FileNotFoundError:
        raise Http404("Evidence file is missing from storage.")

    filename = report.evidence_original_name or os.path.basename(report.evidence.name)
    content_type, _ = mimetypes.guess_type(filename)
    response = FileResponse(
        file_handle,
        content_type=content_type or "application/octet-stream",
        as_attachment=True,
        filename=filename,
    )
    response["X-Content-Type-Options"] = "nosniff"
    return response
