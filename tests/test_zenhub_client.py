from django.test import SimpleTestCase

from apps.sync.models import RawApiPayload


class RawPayloadSourceTests(SimpleTestCase):
    def test_github_source_constant_exists(self):
        self.assertEqual(RawApiPayload.SOURCE_GITHUB, "github")
