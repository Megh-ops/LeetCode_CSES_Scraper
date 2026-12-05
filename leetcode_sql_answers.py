import os
import time
import requests
from bs4 import BeautifulSoup
from pathlib import Path

LEETCODE_SESSION = os.environ.get("LEETCODE_SESSION")
CSRF_TOKEN = os.environ.get("CSRF_TOKEN")

if not LEETCODE_SESSION or not CSRF_TOKEN:
    raise ValueError("Set LEETCODE_SESSION and CSRF_TOKEN environment variables first.")

URL = "https://leetcode.com/graphql"

session = requests.Session()
session.cookies.update({
    "LEETCODE_SESSION": LEETCODE_SESSION,
    "csrftoken": CSRF_TOKEN,
})
session.headers.update({
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "x-csrftoken": CSRF_TOKEN,
    "Origin": "https://leetcode.com",
    "Referer": "https://leetcode.com",
})

# 1. Fetch all problems in the 'top-sql-50' study plan and check their status
plan_query = {
    "query": """
    query studyPlanDetail($slug: String!) {
      studyPlanV2Detail(planSlug: $slug) {
        planSubGroups {
          name
          questions {
            questionFrontendId
            title
            titleSlug
            status
          }
        }
      }
    }
    """,
    "variables": {"slug": "top-sql-50"},
}

plan_res = session.post(URL, json=plan_query).json()
sub_groups = plan_res["data"]["studyPlanV2Detail"]["planSubGroups"]

# Filter for problems where status is 'AC' (Accepted) or 'SOLVED'
solved_questions = []
for group in sub_groups:
    for q in group["questions"]:
        if q.get("status") in ("AC", "SOLVED", "PAST_SOLVED"):
            solved_questions.append(q)

print(f"Found {len(solved_questions)} solved problems in SQL 50.\n")

output_dir = Path("sql_50_solutions")
output_dir.mkdir(parents=True, exist_ok=True)

# 2. Loop through each solved question to get its statement + latest accepted submission
for problem_number, q in enumerate(solved_questions, start=1):
    slug = q["titleSlug"]
    session.headers.update({"Referer": f"https://leetcode.com/problems/{slug}/"})

    # Fetch problem description and latest submission ID for this specific problem
    q_and_sub_query = {
        "query": """
        query getQuestionAndSubs($titleSlug: String!) {
          question(titleSlug: $titleSlug) {
            content
          }
          questionSubmissionList(offset: 0, limit: 10, questionSlug: $titleSlug) {
            submissions {
              id
              statusDisplay
              lang
            }
          }
        }
        """,
        "variables": {"titleSlug": slug},
    }

    q_res = session.post(URL, json=q_and_sub_query).json()["data"]
    raw_html = q_res["question"]["content"]
    clean_statement = BeautifulSoup(raw_html, "html.parser").get_text("\n", strip=True)

    # Pick the latest 'Accepted' submission (falls back to latest attempt if none)
    subs = q_res["questionSubmissionList"]["submissions"]
    ac_subs = [s for s in subs if s["statusDisplay"] == "Accepted"]
    target_sub = ac_subs[0] if ac_subs else (subs[0] if subs else None)

    code_output = "No submission found."
    solution_code = ""
    language = ""
    if target_sub:
        detail_query = {
            "query": """
            query submissionDetails($submissionId: Int!) {
              submissionDetails(submissionId: $submissionId) {
                code
                lang {
                  name
                }
              }
            }
            """,
            "variables": {"submissionId": int(target_sub["id"])},
        }
        detail_res = session.post(URL, json=detail_query).json()
        sub_details = detail_res.get("data", {}).get("submissionDetails")
        if sub_details:
            language = sub_details["lang"]["name"]
            solution_code = sub_details["code"]
            code_output = f"-- Language: {language}\n{solution_code}"

    problem_file = output_dir / f"{problem_number}.txt"
    problem_file.write_text(
        f"# {problem_number}. {q['title']}\n\n"
        f"**Slug:** `{slug}`\n\n"
        "## Problem Statement\n\n"
        f"{clean_statement}\n",
        encoding="utf-8",
    )

    sql_file = output_dir / f"{problem_number}.sql"
    sql_file.write_text(
        solution_code.rstrip() + "\n" if solution_code else "-- No submission found.\n",
        encoding="utf-8",
    )

    print("=" * 70)
    print(f"{q['questionFrontendId']}. {q['title']} ({slug})")
    print("=" * 70)
    print("--- PROBLEM STATEMENT ---")
    print(clean_statement)
    print("\n--- YOUR LATEST CODE ---")
    print(code_output)
    print("\n")

    # Small pause to avoid hitting LeetCode's GraphQL rate limit
    time.sleep(0.5)
