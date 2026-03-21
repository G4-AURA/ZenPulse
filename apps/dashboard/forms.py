from django import forms

from apps.workitems.models import Developer, PullRequest, Sprint


class DashboardFilterForm(forms.Form):
    sprint = forms.ModelChoiceField(queryset=Sprint.objects.order_by("-start_date"), required=False)
    developer = forms.ModelChoiceField(queryset=Developer.objects.order_by("github_username"), required=False)
    branch = forms.ChoiceField(
        required=False,
        initial=PullRequest.BRANCH_DEVELOP,
        choices=[
            (PullRequest.BRANCH_DEVELOP, "develop"),
            (PullRequest.BRANCH_MAIN, "main"),
        ],
    )
    date_from = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
