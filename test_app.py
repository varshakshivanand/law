"""
AEGIS LAW - Automated End-to-End Test Suite
Tests authentication, RAG pipeline, multi-language responses,
conversation recording, search, bookmarks, and document metadata.
"""

import sys
import unittest
from fastapi.testclient import TestClient
from app import app

client = TestClient(app)

class AegisLawTestSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Authenticate with admin demo user
        res = client.post("/api/auth/login", json={
            "email": "admin@aegislaw.in",
            "password": "Aegis@Admin2026"
        })
        assert res.status_code == 200, f"Login failed: {res.text}"
        data = res.json()
        cls.token = data["data"]["token"]
        cls.headers = {"Authorization": f"Bearer {cls.token}"}

    def test_01_health_and_status(self):
        res = client.get("/api/config/status")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["app_name"], "AEGIS LAW")
        self.assertGreater(data["vector_chunks"], 0)
        print("✓ Health and vector store check passed (Chunks indexed:", data["vector_chunks"], ")")

    def test_02_registration_and_login(self):
        test_email = f"advocate_test_{abs(hash('test')) % 10000}@aegislaw.in"
        reg_res = client.post("/api/auth/register", json={
            "email": test_email,
            "password": "TestPassword@123",
            "full_name": "Advocate Ananya Deshmukh",
            "phone": "+91 9988776655",
            "preferred_language": "hi"
        })
        self.assertEqual(reg_res.status_code, 200)
        self.assertTrue(reg_res.json()["success"])

        # Test login with new credentials
        login_res = client.post("/api/auth/login", json={
            "email": test_email,
            "password": "TestPassword@123"
        })
        self.assertEqual(login_res.status_code, 200)
        self.assertIn("token", login_res.json()["data"])
        print("✓ User registration and authentication test passed")

    def test_03_rag_legal_query(self):
        res = client.post("/api/chat/ask", headers=self.headers, json={
            "question": "What are my constitutional protections under Article 21?",
            "language": "en"
        })
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["success"])
        self.assertIn("Article 21", data["answer"])
        self.assertGreater(len(data["sources"]), 0)
        print("✓ RAG Legal Query passed (Retrieved", len(data["sources"]), "verified citations)")

    def test_04_rag_multilanguage_hindi(self):
        res = client.post("/api/chat/ask", headers=self.headers, json={
            "question": "आईटी अधिनियम धारा 66D के तहत सजा क्या है?",
            "language": "hi"
        })
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["success"])
        self.assertIn("कानूनी", data["answer"])
        print("✓ Multi-language (Hindi) RAG synthesis passed")

    def test_05_zero_hallucination_constraint(self):
        # Query that is completely outside legal corpus
        res = client.post("/api/chat/ask", headers=self.headers, json={
            "question": "How do you cook spicy biryani with saffron?",
            "language": "en"
        })
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("Insufficient Verified Information", data["answer"])
        print("✓ Zero-hallucination constraint enforcement passed")

    def test_06_legal_search(self):
        res = client.get("/api/search?q=Consumer+Protection", headers=self.headers)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["success"])
        self.assertGreater(len(data["results"]), 0)
        print("✓ Legal search engine returned", len(data["results"]), "statutory results")

    def test_07_saved_answers_lifecycle(self):
        # Save answer
        save_res = client.post("/api/saved-answers", headers=self.headers, json={
            "question": "What is the penalty under IT Act Section 66?",
            "answer": "Punishable with imprisonment up to three years or fine up to five lakh rupees.",
            "sources": [{"title": "Information Technology Act", "section": "Section 66"}]
        })
        self.assertEqual(save_res.status_code, 200)
        saved_id = save_res.json()["saved_answer"]["id"]

        # Retrieve saved answers
        get_res = client.get("/api/saved-answers", headers=self.headers)
        self.assertEqual(get_res.status_code, 200)
        items = get_res.json()["saved_answers"]
        self.assertTrue(any(i["id"] == saved_id for i in items))

        # Delete saved answer
        del_res = client.delete(f"/api/saved-answers/{saved_id}", headers=self.headers)
        self.assertEqual(del_res.status_code, 200)
        print("✓ Saved answers bookmark lifecycle passed")

    def test_08_profile_and_notifications(self):
        # Profile update with Government Authority designation
        authority = "Specified Government Legal Authority — Legal Aid & Statutory Compliance (Demo)"
        prof_res = client.put("/api/profile", headers=self.headers, json={
            "full_name": "Advocate Vikramaditya (Government Authority)",
            "phone": "+91 9876543210",
            "preferred_language": "en",
            "authority_designation": authority
        })
        self.assertEqual(prof_res.status_code, 200)
        self.assertEqual(prof_res.json()["profile"]["full_name"], "Advocate Vikramaditya (Government Authority)")
        self.assertEqual(prof_res.json()["profile"]["authority_designation"], authority)

        # Notifications
        notif_res = client.get("/api/notifications", headers=self.headers)
        self.assertEqual(notif_res.status_code, 200)
        print("✓ Profile update and notification endpoints passed")

    def test_09_lawyer_directory_and_categories(self):
        # Categories endpoint
        cat_res = client.get("/api/lawyers/meta/categories")
        self.assertEqual(cat_res.status_code, 200)
        data = cat_res.json()
        self.assertEqual(len(data["specializations"]), 10)
        self.assertIn("Criminal Lawyer", data["specializations"])
        self.assertIn("Cyber Crime Lawyer", data["specializations"])
        self.assertIn("Property Lawyer", data["specializations"])

        # Query lawyers in real Karnataka target towns & check nearby fallback
        lawyers_res = client.get("/api/lawyers?specialization=Property+Lawyer&city=Challakere", headers=self.headers)
        self.assertEqual(lawyers_res.status_code, 200)
        ldata = lawyers_res.json()
        self.assertGreater(ldata["total"], 0)
        self.assertEqual(ldata["lawyers"][0]["city"], "Challakere")
        self.assertEqual(ldata["lawyers"][0]["verification_status"], "Publicly Listed")
        print("✓ Lawyer directory search, target Karnataka location & specialization filters passed")

    def test_10_lawyer_details(self):
        lawyers_res = client.get("/api/lawyers", headers=self.headers)
        first_lawyer = lawyers_res.json()["lawyers"][0]
        lawyer_id = first_lawyer["id"]

        detail_res = client.get(f"/api/lawyers/{lawyer_id}", headers=self.headers)
        self.assertEqual(detail_res.status_code, 200)
        detail = detail_res.json()["lawyer"]
        self.assertEqual(detail["id"], lawyer_id)
        self.assertIn("bar_council_id", detail)
        self.assertIn("qualifications", detail)
        print("✓ Lawyer detailed profile retrieval passed")

    def test_11_ai_case_analysis_endpoint(self):
        res = client.post("/api/lawyers/analyze-case", headers=self.headers, json={
            "query": "My landlord is refusing to return my security deposit in Challakere.",
            "city": "Challakere"
        })
        self.assertEqual(res.status_code, 200)
        data = res.json()
        analysis = data["analysis"]
        self.assertTrue(analysis["has_recommendation"])
        self.assertEqual(analysis["preferred_location"], "Challakere")
        self.assertIn(analysis["recommended_specialization"], ["Property Lawyer", "Civil Lawyer"])
        self.assertGreater(len(data["matching_lawyers"]), 0)
        self.assertEqual(data["matching_lawyers"][0]["city"], "Challakere")
        print("✓ AI Case analysis & advocate recommendation passed")

    def test_12_chat_with_lawyer_recommendation(self):
        res = client.post("/api/chat/ask", headers=self.headers, json={
            "question": "Someone stole my identity and committed an online financial scam under IT Act",
            "language": "en"
        })
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("lawyer_recommendation", data)
        rec = data["lawyer_recommendation"]
        self.assertEqual(rec["recommended_specialization"], "Cyber Crime Lawyer")
        print("✓ AI Chat automatic lawyer recommendation integration passed")

    def test_13_security_controls(self):
        # 1. Security HTTP headers check
        root_res = client.get("/")
        self.assertEqual(root_res.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(root_res.headers.get("X-Frame-Options"), "DENY")
        self.assertIn("frame-ancestors 'none'", root_res.headers.get("Content-Security-Policy", ""))

        # 2. Unauthenticated rejection
        unauth_res = client.get("/api/lawyers")
        self.assertEqual(unauth_res.status_code, 401)

        # 3. Weak password (< 8 chars) rejection
        weak_res = client.post("/api/auth/register", json={
            "email": "weak_pwd_user@aegislaw.in",
            "password": "short",
            "full_name": "Weak Test"
        })
        self.assertEqual(weak_res.status_code, 400)

        # 4. Non-admin RBAC enforcement on admin endpoints
        user_email = f"std_user_{abs(hash('rbac')) % 10000}@aegislaw.in"
        reg_res = client.post("/api/auth/register", json={
            "email": user_email,
            "password": "StrongPassword@123",
            "full_name": "Standard Citizen"
        })
        if reg_res.status_code == 200:
            std_token = reg_res.json()["data"]["token"]
        else:
            login_res = client.post("/api/auth/login", json={
                "email": user_email,
                "password": "StrongPassword@123"
            })
            std_token = login_res.json()["data"]["token"]
        std_headers = {"Authorization": f"Bearer {std_token}"}

        rbac_res = client.post("/api/lawyers", headers=std_headers, json={
            "full_name": "Unauthorized Add",
            "specialization": "Civil Lawyer",
            "experience_years": 5,
            "city": "Delhi",
            "qualifications": "LL.B"
        })
        self.assertEqual(rbac_res.status_code, 403)

        # 5. Path traversal upload rejection (even by admin)
        traversal_res = client.post(
            "/api/documents/upload",
            headers=self.headers,
            files={"file": ("../../evil.txt", b"malicious", "text/plain")}
        )
        self.assertEqual(traversal_res.status_code, 400)

        # 6. Unsafe javascript: URL rejection in lawyer profile
        bad_url_res = client.post("/api/lawyers", headers=self.headers, json={
            "full_name": "XSS URL Test",
            "specialization": "Civil Lawyer",
            "experience_years": 5,
            "city": "Delhi",
            "qualifications": "LL.B",
            "booking_url": "javascript:alert(1)"
        })
        self.assertEqual(bad_url_res.status_code, 422)
        print("✓ Security controls (headers, RBAC, password policy, path traversal, URL validation) passed")

    def test_14_laws_catalog_and_document_analysis(self):
        # 1. Public laws catalog search for Landing Page
        pub_res = client.get("/api/laws/public?q=Constitution")
        self.assertEqual(pub_res.status_code, 200)
        pub_data = pub_res.json()
        self.assertGreater(pub_data["total_acts"], 0)
        self.assertIn("official_url", pub_data["acts"][0])

        # 2. Authenticated categories & acts list
        auth_laws = client.get("/api/laws", headers=self.headers)
        self.assertEqual(auth_laws.status_code, 200)
        self.assertEqual(len(auth_laws.json()["categories"]), 10)

        # 3. RAG response includes official_url, step_by_step, next_actions, and outdated IPC notice
        chat_res = client.post("/api/chat/ask", headers=self.headers, json={
            "question": "What happened to IPC 420 cheating under BNS 318?",
            "language": "en"
        })
        self.assertEqual(chat_res.status_code, 200)
        cdata = chat_res.json()
        self.assertGreater(len(cdata["step_by_step"]), 0)
        self.assertGreater(len(cdata["next_actions"]), 0)
        self.assertIn("official_url", cdata["sources"][0])
        self.assertGreater(len(cdata["safety_notice"]["outdated_notes"]), 0)

        # 4. Authenticated user Document Analysis (private temp extraction + grounded RAG)
        sample_notice = (
            b"LEGAL NOTICE DATED 12 Oct 2026: Landlord refuses to return Rs. 50000 security deposit. "
            b"Cheating under Section 318 BNS and Consumer Protection Act 2019 remedies apply."
        )
        analyze_res = client.post(
            "/api/documents/analyze",
            headers=self.headers,
            files={"file": ("tenant_notice.txt", sample_notice, "text/plain")},
            data={"language": "en"}
        )
        self.assertEqual(analyze_res.status_code, 200)
        analysis = analyze_res.json()["analysis"]
        self.assertEqual(analysis["filename"], "tenant_notice.txt")
        self.assertGreater(analysis["word_count"], 10)
        self.assertGreater(len(analysis["next_actions"]), 0)
        print("✓ Legal catalog, official links, outdated statute notices & document analysis passed")

    def test_15_dpdp_pii_redactor_and_expanded_hybrid_rag(self):
        from backend.pii_redactor import PIIRedactor
        sample = "My Aadhaar is 1234 5678 9012, PAN ABCDE1234F, phone +91 9876543210, email citizen@example.com."
        res = PIIRedactor.redact(sample)
        self.assertEqual(res["masked_count"], 4)
        self.assertNotIn("1234 5678 9012", res["redacted_text"])
        self.assertNotIn("ABCDE1234F", res["redacted_text"])
        self.assertNotIn("9876543210", res["redacted_text"])
        self.assertNotIn("citizen@example.com", res["redacted_text"])

        # Query newly added BNSS 2023 statutory corpus via Hybrid RRF Retrieval
        chat_res = client.post("/api/chat/ask", headers=self.headers, json={
            "question": "What is Zero FIR under Section 173 BNSS? Call me at 9876543210",
            "language": "en"
        })
        self.assertEqual(chat_res.status_code, 200)
        cdata = chat_res.json()
        self.assertIn("BNSS", cdata["answer"])
        self.assertIn("digital_portal", cdata)
        self.assertEqual(cdata["privacy_guard"]["pii_masked_count"], 1)
        self.assertTrue(cdata["citation_verified"])
        print("✓ DPDP PII Redactor, expanded BNSS/RERA/Labour corpus & hybrid RRF retrieval passed")

    def test_16_audit_flagging_and_all_five_locations(self):
        audit_res = client.get("/api/admin/lawyers/audit", headers=self.headers)
        self.assertEqual(audit_res.status_code, 200)
        audit = audit_res.json()
        self.assertGreaterEqual(audit["totals"]["flagged_legacy_count"], 12)
        # Ensure all 5 target Karnataka locations have publicly documented advocates
        for town in ["Chitradurga", "Challakere", "Davanagere", "Honnali", "Shivamogga"]:
            r = client.get(f"/api/lawyers?city={town}", headers=self.headers)
            self.assertEqual(r.status_code, 200)
            self.assertGreater(r.json()["total"], 0, f"Expected real advocates for {town}")
        # Verify nearby distance fallback activates when specific town+spec returns 0
        near_res = client.get("/api/lawyers?specialization=Cyber+Crime+Lawyer&city=Honnali", headers=self.headers)
        self.assertEqual(near_res.status_code, 200)
        self.assertGreater(len(near_res.json().get("nearby_lawyers", [])), 0)
        print("✓ Legacy audit flagging & all 5 Karnataka location queries + nearby fallback passed")

    def test_17_ai_chat_location_match_challakere(self):
        res = client.post("/api/chat/ask", headers=self.headers, json={
            "question": "I have a property dispute in Challakere.",
            "language": "en"
        })
        self.assertEqual(res.status_code, 200)
        rec = res.json()["lawyer_recommendation"]
        self.assertEqual(rec["preferred_location"], "Challakere")
        self.assertEqual(rec["recommended_specialization"], "Property Lawyer")
        self.assertGreater(len(rec.get("matching_advocates", [])), 0)
        self.assertEqual(rec["matching_advocates"][0]["city"], "Challakere")
        print("✓ AI Chat Challakere property dispute location-matched advocate recommendation passed")

    def test_18_verification_statuses_and_corrections(self):
        # Create temporary test advocate record to exercise verification + correction + cleanup
        create_res = client.post("/api/lawyers", headers=self.headers, json={
            "full_name": "Adv. Temp Test Practitioner",
            "specialization": "Civil Lawyer",
            "city": "Honnali",
            "district": "Davanagere",
            "verification_status": "Verification Pending",
            "source_name": "Unit Test Registry",
        })
        self.assertEqual(create_res.status_code, 200)
        tid = create_res.json()["lawyer"]["id"]
        self.assertEqual(create_res.json()["lawyer"]["is_verified"], 0)

        # Transition through Enrolment Details Checked
        ver_res = client.post(f"/api/lawyers/{tid}/verify", headers=self.headers, json={
            "verification_status": "Enrolment Details Checked",
            "evidence_note": "Checked against test KSBC ref",
            "bar_council_id": "KAR/TEST/2026"
        })
        self.assertEqual(ver_res.status_code, 200)
        self.assertEqual(ver_res.json()["lawyer"]["is_verified"], 1)

        # Submit correction & consent, then approve
        corr_res = client.post(f"/api/lawyers/{tid}/corrections", headers=self.headers, json={
            "proposed_changes": {"consultation_fees": "INR 500"},
            "consent_to_publish": True
        })
        self.assertEqual(corr_res.status_code, 200)
        cid = corr_res.json()["correction_request"]["id"]
        rev_res = client.post(f"/api/admin/corrections/{cid}/review", headers=self.headers, json={
            "decision": "Approved",
            "reviewer_notes": "Confirmed consent"
        })
        self.assertEqual(rev_res.status_code, 200)
        # Cleanup test advocate
        del_res = client.delete(f"/api/lawyers/{tid}", headers=self.headers)
        self.assertEqual(del_res.status_code, 200)
        print("✓ 4-status verification workflow, correction requests & consent enforcement passed")

    def test_19_chamber_consent_allocation_and_appointments(self):
        temp_adv = client.post("/api/lawyers", headers=self.headers, json={
            "full_name": "Adv. Temp Chamber Test",
            "specialization": "Property Lawyer",
            "city": "Chitradurga",
            "district": "Chitradurga",
            "source_name": "Unit Test",
        }).json()["lawyer"]
        adv_id = temp_adv["id"]
        ch_res = client.post("/api/chambers", headers=self.headers, json={
            "chamber_name": "Test Chamber Wing A",
            "chamber_address": "District Court Complex, Chitradurga - 577501",
            "district": "Chitradurga",
            "town": "Chitradurga",
            "working_days": "Mon-Fri",
            "consultation_hours": "10:30 AM - 4:30 PM",
            "chamber_capacity": 2
        })
        self.assertEqual(ch_res.status_code, 200)
        ch_id = ch_res.json()["chamber"]["id"]

        # Allocation starts strictly as Pending Consent
        alloc_res = client.post(f"/api/chambers/{ch_id}/allocate", headers=self.headers, json={
            "lawyer_id": adv_id,
            "notes": "Proposed room allocation"
        })
        self.assertEqual(alloc_res.status_code, 200)
        alloc = alloc_res.json()["allocation"]
        self.assertEqual(alloc["allocation_status"], "Pending Consent")

        # Advocate/Admin explicit acceptance moves status to Allocated
        resp_res = client.post(f"/api/chambers/allocations/{alloc['id']}/respond", headers=self.headers, json={
            "decision": "Accepted",
            "notes": "Consent confirmed"
        })
        self.assertEqual(resp_res.status_code, 200)
        self.assertEqual(resp_res.json()["allocation"]["allocation_status"], "Allocated")

        # Publish real slot & book consultation
        slot_res = client.post("/api/consultations/slots", headers=self.headers, json={
            "lawyer_id": adv_id,
            "chamber_id": ch_id,
            "slot_date": "2026-12-20",
            "start_time": "11:00 AM",
            "end_time": "11:30 AM",
            "consultation_mode": "In-person"
        })
        self.assertEqual(slot_res.status_code, 200)
        slot_id = slot_res.json()["slot"]["id"]

        appt_res = client.post("/api/consultations/appointments", headers=self.headers, json={
            "lawyer_id": adv_id,
            "slot_id": slot_id,
            "legal_category": "Civil Lawyer",
            "case_summary": "Property boundary verification inquiry in Chitradurga",
            "consultation_mode": "In-person"
        })
        self.assertEqual(appt_res.status_code, 200)
        appt_id = appt_res.json()["appointment"]["id"]
        self.assertEqual(appt_res.json()["appointment"]["appointment_status"], "Requested")

        conf_res = client.post(f"/api/consultations/appointments/{appt_id}/respond", headers=self.headers, json={
            "decision": "Confirmed",
            "advocate_notes": "Bring certified sale deed copy"
        })
        self.assertEqual(conf_res.status_code, 200)
        self.assertEqual(conf_res.json()["appointment"]["appointment_status"], "Confirmed")

        # Cleanup temporary test advocate, chamber, slot & appointment so live DB stays clean
        from backend.auth_service import get_db_connection
        conn = get_db_connection()
        conn.execute("DELETE FROM appointments WHERE id = ?", (appt_id,))
        conn.execute("DELETE FROM consultation_slots WHERE id = ?", (slot_id,))
        conn.execute("DELETE FROM chamber_allocations WHERE chamber_id = ?", (ch_id,))
        conn.execute("DELETE FROM chambers WHERE id = ?", (ch_id,))
        conn.execute("DELETE FROM verification_records WHERE lawyer_id = ?", (adv_id,))
        conn.execute("DELETE FROM lawyers WHERE id = ?", (adv_id,))
        conn.commit()
        conn.close()
        print("✓ Chamber consent allocation, slot publishing & appointment confirmation workflow passed")

    def test_20_import_validation_export_and_standalone_pages(self):
        # JSON import duplicate rejection & zero auto-verification
        imp_res = client.post("/api/admin/lawyers/import-json", headers=self.headers, json={
            "records": [
                {
                    "full_name": "Adv. H.S. Maheshwarappa",
                    "city": "Chitradurga",
                    "specialization": "Civil Lawyer"
                },
                {
                    "full_name": "Adv. Import Audit Sample",
                    "city": "Davanagere",
                    "specialization": "Civil Lawyer",
                    "source_url": "https://davanagere.dcourts.gov.in/"
                }
            ]
        })
        self.assertEqual(imp_res.status_code, 200)
        imp = imp_res.json()
        self.assertEqual(imp["skipped_duplicates_count"], 1)
        if imp["imported"]:
            self.assertEqual(imp["imported"][0]["verification_status"], "Publicly Listed")
            client.delete(f"/api/lawyers/{imp['imported'][0]['id']}", headers=self.headers)

        # Standalone HTML routes + Excel/CSV export checks
        self.assertEqual(client.get("/directory").status_code, 200)
        self.assertEqual(client.get("/consultations").status_code, 200)
        xlsx_res = client.get("/api/admin/lawyers/export/xlsx", headers=self.headers)
        self.assertEqual(xlsx_res.status_code, 200)
        self.assertTrue(xlsx_res.content.startswith(b"PK"))
        csv_res = client.get("/api/admin/lawyers/export/csv", headers=self.headers)
        self.assertEqual(csv_res.status_code, 200)
        print("✓ Import duplicate validation, zero auto-verify, Excel .xlsx/CSV exports & standalone pages passed")

    def test_21_advocate_portal_self_management_and_rbac(self):
        # 1. Create temporary test advocate & temporary test user account
        adv = client.post("/api/lawyers", headers=self.headers, json={
            "full_name": "Adv. Temp Portal Tester",
            "specialization": "Family Lawyer",
            "city": "Davanagere",
            "district": "Davanagere",
            "source_name": "Unit Test Portal"
        }).json()["lawyer"]
        adv_id = adv["id"]

        adv_email = f"adv_portal_{abs(hash('advportal')) % 10000}@aegislaw.in"
        reg = client.post("/api/auth/register", json={
            "email": adv_email,
            "password": "AdvocatePass@2026",
            "full_name": "Adv. Portal Account"
        })
        if reg.status_code == 200:
            adv_user = reg.json()["data"]["user"]
            adv_tok = reg.json()["data"]["token"]
        else:
            lg = client.post("/api/auth/login", json={"email": adv_email, "password": "AdvocatePass@2026"}).json()
            adv_user = lg["data"]["user"]
            adv_tok = lg["data"]["token"]

        # Unlinked user blocked (403)
        self.assertEqual(client.get("/api/advocate/me/profile", headers={"Authorization": f"Bearer {adv_tok}"}).status_code, 403)

        # Link account via admin
        link_res = client.post("/api/admin/users/link-advocate", headers=self.headers, json={
            "user_id": adv_user["id"],
            "advocate_id": adv_id,
            "role": "advocate"
        })
        self.assertEqual(link_res.status_code, 200)
        adv_headers = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'email': adv_email, 'password': 'AdvocatePass@2026'}).json()['data']['token']}"}

        # Linked advocate loads own portal & updates fees/availability/consent
        portal_res = client.get("/api/advocate/me/profile", headers=adv_headers)
        self.assertEqual(portal_res.status_code, 200)
        up_res = client.put("/api/advocate/me/profile", headers=adv_headers, json={
            "consultation_mode": "Video",
            "consultation_fees": "INR 500",
            "languages": "Kannada, English",
            "experience_years": 7,
            "chamber_address": "Court Road, Davanagere",
            "confirm_consent": True
        })
        self.assertEqual(up_res.status_code, 200)
        # Strict verification rule: advocate self-update grants consent ONLY and never self-promotes to verified!
        self.assertEqual(up_res.json()["lawyer"]["consent_status"], "Granted")
        self.assertEqual(up_res.json()["lawyer"]["verification_status"], "Publicly Listed")
        self.assertEqual(up_res.json()["lawyer"]["is_verified"], 0)

        # Publish & delete own unbooked slot
        sl_res = client.post("/api/consultations/slots", headers=adv_headers, json={
            "lawyer_id": adv_id, "slot_date": "2026-12-29", "start_time": "10:00 AM", "end_time": "10:30 AM", "consultation_mode": "Video"
        })
        self.assertEqual(sl_res.status_code, 200)
        sl_id = sl_res.json()["slot"]["id"]
        self.assertEqual(client.delete(f"/api/consultations/slots/{sl_id}", headers=adv_headers).status_code, 200)

        from backend.auth_service import get_db_connection
        conn = get_db_connection()
        conn.execute("DELETE FROM verification_records WHERE lawyer_id = ?", (adv_id,))
        conn.execute("DELETE FROM lawyers WHERE id = ?", (adv_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (adv_user["id"],))
        conn.commit()
        conn.close()
        print("✓ Advocate login access, RBAC, strict non-self-verification & portal passed")

    def test_22_appointment_full_lifecycle_and_duplicate_block(self):
        adv = client.post("/api/lawyers", headers=self.headers, json={
            "full_name": "Adv. Temp Booking Lifecycle",
            "specialization": "Property Lawyer",
            "city": "Shivamogga",
            "district": "Shivamogga",
            "source_name": "Unit Test Booking"
        }).json()["lawyer"]
        adv_id = adv["id"]

        cit_email = f"cit_book_{abs(hash('citbook')) % 10000}@aegislaw.in"
        reg = client.post("/api/auth/register", json={"email": cit_email, "password": "CitizenPass@2026", "full_name": "Citizen Tester"})
        cit_data = reg.json()["data"] if reg.status_code == 200 else client.post("/api/auth/login", json={"email": cit_email, "password": "CitizenPass@2026"}).json()["data"]
        cit_hdr = {"Authorization": f"Bearer {cit_data['token']}"}

        # Book #1 -> Requested
        ap1 = client.post("/api/consultations/appointments", headers=cit_hdr, json={
            "lawyer_id": adv_id, "consultation_mode": "Phone", "case_summary": "Land Khata dispute inquiry",
            "requested_date": "2026-12-30", "requested_time": "03:00 PM"
        })
        self.assertEqual(ap1.status_code, 200)
        ap1_id = ap1.json()["appointment"]["id"]

        # Duplicate exact date/time blocked (400)
        dup = client.post("/api/consultations/appointments", headers=cit_hdr, json={
            "lawyer_id": adv_id, "consultation_mode": "Phone", "case_summary": "Duplicate check inquiry",
            "requested_date": "2026-12-30", "requested_time": "03:00 PM"
        })
        self.assertEqual(dup.status_code, 400)

        # Confirmed -> Completed
        self.assertEqual(client.post(f"/api/consultations/appointments/{ap1_id}/respond", headers=self.headers, json={"decision": "Confirmed"}).status_code, 200)
        comp = client.post(f"/api/consultations/appointments/{ap1_id}/respond", headers=self.headers, json={"decision": "Completed"})
        self.assertEqual(comp.status_code, 200)
        self.assertEqual(comp.json()["appointment"]["appointment_status"], "Completed")

        # Cannot re-confirm an already Completed booking
        reopen = client.post(f"/api/consultations/appointments/{ap1_id}/respond", headers=self.headers, json={"decision": "Confirmed"})
        self.assertEqual(reopen.status_code, 400)

        # Past date rejected (400)
        past = client.post("/api/consultations/appointments", headers=cit_hdr, json={
            "lawyer_id": adv_id, "consultation_mode": "Phone", "case_summary": "Past date test",
            "requested_date": "2020-01-10", "requested_time": "10:00 AM"
        })
        self.assertEqual(past.status_code, 400)

        # Book #2 -> Citizen Cancelled
        ap2 = client.post("/api/consultations/appointments", headers=cit_hdr, json={
            "lawyer_id": adv_id, "consultation_mode": "Video", "case_summary": "Tenancy agreement review",
            "requested_date": "2026-12-31", "requested_time": "04:00 PM"
        }).json()["appointment"]["id"]
        canc = client.post(f"/api/consultations/appointments/{ap2}/respond", headers=cit_hdr, json={"decision": "Cancelled"})
        self.assertEqual(canc.status_code, 200)
        self.assertEqual(canc.json()["appointment"]["appointment_status"], "Cancelled")

        from backend.auth_service import get_db_connection
        conn = get_db_connection()
        conn.execute("DELETE FROM notifications WHERE user_id = ?", (cit_data["user"]["id"],))
        conn.execute("DELETE FROM appointments WHERE user_id = ?", (cit_data["user"]["id"],))
        conn.execute("DELETE FROM verification_records WHERE lawyer_id = ?", (adv_id,))
        conn.execute("DELETE FROM lawyers WHERE id = ?", (adv_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (cit_data["user"]["id"],))
        conn.commit()
        conn.close()
        print("✓ Full booking lifecycle (Requested/Confirmed/Completed/Cancelled), past-date & duplicate checks passed")

    def test_23_regression_test_a_and_b_multilingual(self):
        # TEST A: Landlord eviction without proper notice (EN / KN / HI)
        test_a_cases = [
            ("en", "My landlord is trying to evict me from my rented house without giving proper notice. What are my legal rights in India?"),
            ("kn", "ನನ್ನ ಮನೆ ಮಾಲೀಕರು ಸರಿಯಾದ ನೋಟಿಸ್ ನೀಡದೆ ಬಾಡಿಗೆ ಮನೆಯಿಂದ ಹೊರಹಾಕಲು ಪ್ರಯತ್ನಿಸುತ್ತಿದ್ದಾರೆ. ಭಾರತದಲ್ಲಿ ನನ್ನ ಕಾನೂನು ಹಕ್ಕುಗಳೇನು?"),
            ("hi", "मेरे मकान मालिक बिना उचित नोटिस दिए मुझे किराए के घर से बेदखल करने की कोशिश कर रहे हैं। भारत में मेरे कानूनी अधिकार क्या हैं?"),
        ]
        for lang, q in test_a_cases:
            r = client.post("/api/chat/ask", headers=self.headers, json={"question": q, "language": lang})
            self.assertEqual(r.status_code, 200)
            d = r.json()
            src_files = [s["source_file"] for s in d["sources"]]
            self.assertTrue(any("rent" in f or "property" in f for f in src_files), f"Test A ({lang}) wrong files: {src_files}")
            self.assertNotIn("constitution_of_india_part3.txt", src_files)
            self.assertNotIn("bnss_criminal_procedure_2023.txt", src_files)
            self.assertIn("106", d["answer"])

        # TEST B: Unauthorized online bank money transfer (EN / KN / HI)
        test_b_cases = [
            ("en", "Someone transferred money from my bank account without my permission through an online transaction. What legal steps can I take in India?"),
            ("kn", "ಯಾರೋ ನನ್ನ ಅನುಮತಿ ಇಲ್ಲದೆ ಆನ್‌ಲೈನ್ ವಹಿವಾಟಿನ ಮೂಲಕ ನನ್ನ ಬ್ಯಾಂಕ್ ಖಾತೆಯಿಂದ ಹಣ ವರ್ಗಾವಣೆ ಮಾಡಿದ್ದಾರೆ. ಭಾರತದಲ್ಲಿ ನಾನು ಯಾವ ಕಾನೂನು ಕ್ರಮ ತೆಗೆದುಕೊಳ್ಳಬಹುದು?"),
            ("hi", "किसी ने मेरी अनुमति के बिना ऑनलाइन लेनदेन के माध्यम से मेरे बैंक खाते से पैसे ट्रांसफर कर लिए। भारत में मैं क्या कानूनी कदम उठा सकता हूँ?"),
        ]
        for lang, q in test_b_cases:
            r = client.post("/api/chat/ask", headers=self.headers, json={"question": q, "language": lang})
            self.assertEqual(r.status_code, 200)
            d = r.json()
            src_files = [s["source_file"] for s in d["sources"]]
            self.assertIn("rbi_unauthorized_electronic_transactions_and_cyber_fraud.txt", src_files)
            self.assertNotIn("constitution_of_india_part3.txt", src_files)
            self.assertIn("1930", d["answer"])
            self.assertIn("cybercrime.gov.in", d["answer"])

        print("✓ Regression TEST A (Eviction) & TEST B (Bank Cyber Fraud) passed in EN, KN & HI without noise")

    def test_24_cross_user_privacy_and_advocate_self_registration(self):
        # Create two distinct test users
        u1 = client.post("/api/auth/register", json={
            "email": "privacy_u1_2026@aegislaw.in", "password": "UserOne@2026", "full_name": "Privacy User One"
        })
        u1_data = u1.json()["data"] if u1.status_code == 200 else client.post("/api/auth/login", json={"email": "privacy_u1_2026@aegislaw.in", "password": "UserOne@2026"}).json()["data"]
        u1_hdr = {"Authorization": f"Bearer {u1_data['token']}"}

        # Standard user cannot escalate authority_designation
        prof_res = client.put("/api/profile", headers=u1_hdr, json={
            "full_name": "Privacy User One", "authority_designation": "Spoofed Government Authority"
        })
        self.assertEqual(prof_res.status_code, 200)
        self.assertEqual(prof_res.json()["profile"]["authority_designation"], "")

        # User 1 creates private conversation & saved answer
        c1 = client.post("/api/chat/conversations", headers=u1_hdr, json={"title": "Private Matter U1"}).json()["conversation"]["id"]

        # Advocate self-registration starts strictly Verification Pending (is_verified=0)
        adv_reg = client.post("/api/auth/register", json={
            "email": "adv_selfreg_2026@aegislaw.in",
            "password": "AdvSelfReg@2026",
            "full_name": "Adv. Self Registered",
            "account_type": "advocate",
            "advocate_city": "Chitradurga",
            "advocate_specialization": "Civil Lawyer",
            "bar_council_id": "KAR/SELFREG/2026"
        })
        adv_data = adv_reg.json()["data"] if adv_reg.status_code == 200 else client.post("/api/auth/login", json={"email": "adv_selfreg_2026@aegislaw.in", "password": "AdvSelfReg@2026"}).json()["data"]
        adv_hdr = {"Authorization": f"Bearer {adv_data['token']}"}
        self.assertEqual(adv_data["user"]["role"], "advocate")

        # User 2 (adv_hdr) MUST NOT access User 1's conversation or bookmark against User 1's conversation
        self.assertEqual(client.get(f"/api/chat/conversations/{c1}/messages", headers=adv_hdr).status_code, 404)
        self.assertEqual(client.delete(f"/api/chat/conversations/{c1}", headers=adv_hdr).status_code, 404)
        self.assertEqual(client.post("/api/saved-answers", headers=adv_hdr, json={
            "conversation_id": c1, "question": "Q", "answer": "A"
        }).status_code, 400)

        # Advocate can open own portal and profile strictly shows Verification Pending
        portal = client.get("/api/advocate/me/profile", headers=adv_hdr)
        self.assertEqual(portal.status_code, 200)
        self.assertEqual(portal.json()["profile"]["verification_status"], "Verification Pending")
        self.assertEqual(portal.json()["profile"]["is_verified"], 0)

        from backend.auth_service import get_db_connection
        conn = get_db_connection()
        conn.execute("DELETE FROM conversations WHERE id = ?", (c1,))
        if adv_data["user"].get("advocate_id"):
            conn.execute("DELETE FROM verification_records WHERE lawyer_id = ?", (adv_data["user"]["advocate_id"],))
            conn.execute("DELETE FROM lawyers WHERE id = ?", (adv_data["user"]["advocate_id"],))
        conn.execute("DELETE FROM users WHERE id IN (?, ?)", (u1_data["user"]["id"], adv_data["user"]["id"]))
        conn.commit()
        conn.close()
        print("✓ Cross-user privacy, authority spoof prevention & strict pending advocate registration passed")

    def test_25_voice_stt_fallback_and_real_audio_rag_pipeline(self):
        # 1. Verify /api/voice/status requires no secret leaks & exposes availability
        st_unauth = client.get("/api/voice/status")
        self.assertEqual(st_unauth.status_code, 401)
        st_res = client.get("/api/voice/status", headers=self.headers)
        self.assertEqual(st_res.status_code, 200)
        st_json = st_res.json()
        self.assertIn("install_hint", st_json)
        self.assertIn("available", st_json)
        self.assertIn("model_id", st_json)

        # 2. Verify empty / invalid audio upload returns 400 clearly
        bad_res = client.post(
            "/api/voice/transcribe",
            headers=self.headers,
            files={"audio": ("empty.wav", b"", "audio/wav")},
            data={"language": "en"}
        )
        self.assertEqual(bad_res.status_code, 400)

        corrupt_res = client.post(
            "/api/voice/transcribe",
            headers=self.headers,
            files={"audio": ("bad.wav", b"not-a-valid-wav-file", "audio/wav")},
            data={"language": "en"}
        )
        self.assertEqual(corrupt_res.status_code, 400)

        # 3. Synthesize REAL spoken audio WAV using Windows SAPI SpVoice (with local Whisper available)
        if not st_json.get("available"):
            self.skipTest(f"Local Whisper dependencies unavailable: {st_json.get('install_hint')}")

        import os
        import subprocess
        import tempfile
        wav_path = tempfile.mktemp(suffix=".wav")
        ps1_path = tempfile.mktemp(suffix=".ps1")
        try:
            with open(ps1_path, "w", encoding="utf-8") as psf:
                psf.write(
                    "$ErrorActionPreference = 'Stop'\n"
                    "$voice = New-Object -ComObject SAPI.SpVoice\n"
                    "$stream = New-Object -ComObject SAPI.SpFileStream\n"
                    "$stream.Format.Type = 18\n"
                    "$stream.Open($args[0], 3, $false)\n"
                    "$voice.AudioOutputStream = $stream\n"
                    "$voice.Rate = -1\n"
                    "$null = $voice.Speak($args[1])\n"
                    "$stream.Close()\n"
                )
            proc = subprocess.run(
                [
                    "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                    "-File", ps1_path, wav_path,
                    "Someone transferred money from my bank account without my permission"
                ],
                capture_output=True, text=True, timeout=30
            )
            self.assertEqual(proc.returncode, 0, f"Speech synthesis failed: {proc.stderr}")
            with open(wav_path, "rb") as f:
                wav_bytes = f.read()
            self.assertGreater(len(wav_bytes), 4000)

            tr_res = client.post(
                "/api/voice/transcribe",
                headers=self.headers,
                files={"audio": ("spoken_legal_query.wav", wav_bytes, "audio/wav")},
                data={"language": "en"}
            )
            self.assertEqual(tr_res.status_code, 200, tr_res.text)
            tr_data = tr_res.json()
            transcript = (tr_data.get("text") or "").strip()
            self.assertEqual(tr_data.get("engine"), "whisper-local")
            self.assertGreater(len(transcript), 10)
            lower_tr = transcript.lower()
            self.assertTrue(
                any(k in lower_tr for k in ["money", "bank", "account", "transferred", "permission"]),
                f"Expected cyber/bank words in real Whisper transcript, got: {transcript!r}"
            )

            # 4. Send the actual Whisper transcript to Verified RAG /api/chat/ask
            rag_res = client.post("/api/chat/ask", headers=self.headers, json={
                "question": transcript,
                "language": "en"
            })
            self.assertEqual(rag_res.status_code, 200, rag_res.text)
            rag_data = rag_res.json()
            answer_lower = (rag_data.get("answer") or "").lower()
            self.assertTrue(any(k in answer_lower for k in ["1930", "rbi", "cyber", "bank"]))
            self.assertGreaterEqual(len(rag_data.get("sources") or []), 1)
            print(f"✓ Real WAV audio -> Whisper STT ('{transcript}') -> Verified Legal RAG pipeline passed")
        finally:
            if os.path.exists(wav_path):
                os.remove(wav_path)
            if os.path.exists(ps1_path):
                os.remove(ps1_path)

if __name__ == "__main__":
    unittest.main()

