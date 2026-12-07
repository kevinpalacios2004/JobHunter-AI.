"""LinkedIn, Indeed y Glassdoor prohíben el scraping y la postulación automática.
En su lugar se leen las alertas de empleo que ellos mismos envían a tu Gmail."""

import re

from bs4 import BeautifulSoup

from app.scrapers.base import JobPosting, Scraper
from app.services.mailbox import fetch_messages

ALERT_SENDERS = {
    "linkedin": ("jobalerts-noreply@linkedin.com", "jobs-noreply@linkedin.com"),
    "indeed": ("alert@indeed.com", "noreply@indeed.com", "donotreply@match.indeed.com"),
    "glassdoor": ("noreply@glassdoor.com", "alerts@glassdoor.com"),
}
LINK_PATTERNS = {
    "linkedin": re.compile(r"https://www\.linkedin\.com/(?:comm/)?jobs/view/(\d+)"),
    "indeed": re.compile(r"https://[a-z.]*indeed\.com/(?:rc/clk|viewjob|pagead/clk)[^\s\"'<>]*"),
    "glassdoor": re.compile(r"https://www\.glassdoor\.[a-z.]+/(?:partner/jobListing|job-listing)[^\s\"'<>]*"),
}


def imap_or(terms: list[str]) -> str:
    """IMAP solo tiene OR binario: OR a (OR b c)."""
    return terms[0] if len(terms) == 1 else f"(OR {terms[0]} {imap_or(terms[1:])})"


class GmailAlertsScraper(Scraper):
    name = "gmail_alerts"

    async def search(self, queries: list[str], max_pages: int) -> list[JobPosting]:
        senders = [s for group in ALERT_SENDERS.values() for s in group]
        query = imap_or([f'FROM "{s}"' for s in senders])
        jobs: dict[str, JobPosting] = {}
        for msg in await fetch_messages(query, since_days=1, limit=50):
            portal = next((p for p, ss in ALERT_SENDERS.items() if msg.sender in ss), None)
            if portal:
                for job in self.parse_alert(portal, msg.html or msg.text):
                    jobs[job.url] = job
        return list(jobs.values())

    def parse_alert(self, portal: str, html: str) -> list[JobPosting]:
        soup = BeautifulSoup(html, "html.parser")
        out: dict[str, JobPosting] = {}
        for a in soup.find_all("a", href=True):
            m = LINK_PATTERNS[portal].search(a["href"])
            title = a.get_text(" ", strip=True)
            if not m or len(title) < 6:
                continue
            url = f"https://www.linkedin.com/jobs/view/{m.group(1)}" if portal == "linkedin" else m.group(0)
            if url in out:
                continue
            # La empresa/ubicación suelen ir en el texto que sigue al enlace
            tail = a.find_parent(["td", "div", "tr"])
            context = tail.get_text(" · ", strip=True) if tail else ""
            parts = [p.strip() for p in context.replace(title, "", 1).split("·") if p.strip()]
            out[url] = JobPosting(
                source=portal,
                url=url,
                title=title[:300],
                company=parts[0][:200] if parts else "Confidencial",
                location=parts[1][:200] if len(parts) > 1 else None,
                description=context[:2000],
            )
        return list(out.values())
