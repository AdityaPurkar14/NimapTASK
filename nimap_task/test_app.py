import os
import sys
import unittest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

# Ensure the root folder is in python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.main import app, seed_database
from app.database import engine, Base, SessionLocal
from app.models import User, Role, Document
from app.rag import get_chroma_collection

class TestFinancialSystem(unittest.TestCase):
    
    @classmethod
    def setUpClass(cls):
        # Setup test database and clean chroma collection
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        seed_database()
        
        # Reset ChromaDB collection
        try:
            collection = get_chroma_collection()
            # Delete all documents by deleting where document_id is not 0 (which matches all positive IDs)
            collection.delete(where={"document_id": {"$gt": 0}})
        except Exception as e:
            print(f"Warning: Could not clear ChromaDB: {e}")
            
        # Create a mock PDF document using ReportLab
        cls.test_pdf_path = "test_financial_report.pdf"
        cls.generate_mock_pdf(cls.test_pdf_path)
        
        # Test client
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        # Clean up the mock PDF file
        if os.path.exists(cls.test_pdf_path):
            os.remove(cls.test_pdf_path)
            
        # Clean up database files if they are local
        db_path = "./app.db"
        # We can keep app.db for running the actual app later, so we don't delete it here.

    @classmethod
    def generate_mock_pdf(cls, file_path: str):
        """
        Generates a 2-page PDF file with financial context for testing.
        """
        c = canvas.Canvas(file_path, pagesize=letter)
        width, height = letter
        
        # Page 1
        c.setFont("Helvetica-Bold", 16)
        c.drawString(100, 750, "NovaCorp Q4 Financial Analysis & Risk Report")
        
        c.setFont("Helvetica", 11)
        c.drawString(100, 700, "Prepared by: NovaCorp Financial Planning Department")
        c.drawString(100, 680, "Date: December 2025")
        
        c.setFont("Helvetica-Bold", 12)
        c.drawString(100, 630, "1. Executive Summary")
        
        c.setFont("Helvetica", 10)
        text_lines_1 = [
            "NovaCorp experienced stable revenue growth of 12% year-over-year in the fourth quarter.",
            "However, the company face significant long-term liabilities and financial constraints.",
            "Our primary financial risk is related to our high debt ratio, which currently stands at 75%.",
            "This elevated debt ratio exposes NovaCorp to potential interest rate hikes and increases",
            "the risk of default. It also limits our ability to secure additional lines of credit",
            "for strategic capital investments or expansion projects.",
            "To mitigate this risk, management is implementing a debt restructuring program in 2026."
        ]
        
        y = 610
        for line in text_lines_1:
            c.drawString(100, y, line)
            y -= 20
            
        # Page 2
        c.showPage()
        c.setFont("Helvetica-Bold", 12)
        c.drawString(100, 750, "2. Operational Expenditure & Contracts")
        
        c.setFont("Helvetica", 10)
        text_lines_2 = [
            "Operational expenses increased by 8% due to rising energy costs and supply chain delays.",
            "Under our current office lease contract, we are committed to paying $45,000 per month.",
            "The lease contract runs until December 2028 with no early termination option.",
            "Additionally, the procurement contract with prime suppliers requires a minimum monthly purchase",
            "of $150,000 in raw materials. Any shortage in order fulfillment will incur a 5% penalty fee."
        ]
        
        y = 720
        for line in text_lines_2:
            c.drawString(100, y, line)
            y -= 20
            
        c.save()
        print(f"Mock PDF generated at {file_path}")

    def test_01_auth_endpoints(self):
        print("\n--- Testing Auth Endpoints ---")
        
        # Test register
        response = self.client.post(
            "/auth/register",
            json={
                "username": "analyst_test",
                "email": "analyst_test@company.com",
                "password": "testpassword123",
                "roles": ["Financial Analyst"]
            }
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["username"], "analyst_test")
        self.assertEqual(data["roles"][0]["role_name"], "Financial Analyst")
        
        # Test login
        response = self.client.post(
            "/auth/login",
            data={
                "username": "analyst_test",
                "password": "testpassword123"
            }
        )
        self.assertEqual(response.status_code, 200)
        token_data = response.json()
        self.assertIn("access_token", token_data)
        self.assertEqual(token_data["username"], "analyst_test")
        self.assertIn("Financial Analyst", token_data["roles"])
        
        # Save token for subsequent tests
        self.__class__.analyst_token = token_data["access_token"]

    def test_02_document_upload_and_rbac(self):
        print("\n--- Testing Document Upload & RBAC ---")
        
        # Try uploading without token
        with open(self.test_pdf_path, "rb") as f:
            response = self.client.post(
                "/documents/upload",
                data={
                    "title": "NovaCorp Q4 Analysis",
                    "company_name": "NovaCorp",
                    "document_type": "report"
                },
                files={"file": ("test_report.pdf", f, "application/pdf")}
            )
        self.assertEqual(response.status_code, 401)
        
        # Upload with analyst token (Allowed)
        headers = {"Authorization": f"Bearer {self.analyst_token}"}
        with open(self.test_pdf_path, "rb") as f:
            response = self.client.post(
                "/documents/upload",
                data={
                    "title": "NovaCorp Q4 Analysis",
                    "company_name": "NovaCorp",
                    "document_type": "report"
                },
                files={"file": ("test_report.pdf", f, "application/pdf")},
                headers=headers
            )
        self.assertEqual(response.status_code, 201)
        doc_data = response.json()
        self.assertEqual(doc_data["title"], "NovaCorp Q4 Analysis")
        self.assertEqual(doc_data["company_name"], "NovaCorp")
        self.assertEqual(doc_data["document_type"], "report")
        self.assertIsNotNone(doc_data["id"])
        
        self.__class__.test_doc_id = doc_data["id"]

    def test_03_document_queries(self):
        print("\n--- Testing Document Fetch & Metadata Search ---")
        headers = {"Authorization": f"Bearer {self.analyst_token}"}
        
        # Get list of documents
        response = self.client.get("/documents", headers=headers)
        self.assertEqual(response.status_code, 200)
        docs = response.json()
        self.assertTrue(len(docs) > 0)
        
        # Get document by ID
        response = self.client.get(f"/documents/{self.test_doc_id}", headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["title"], "NovaCorp Q4 Analysis")
        
        # Search by company name
        response = self.client.get("/documents/search?company_name=NovaCorp", headers=headers)
        self.assertEqual(response.status_code, 200)
        results = response.json()
        self.assertTrue(len(results) > 0)
        self.assertEqual(results[0]["company_name"], "NovaCorp")

    def test_04_rag_endpoints(self):
        print("\n--- Testing RAG Indexing & Retrieval ---")
        headers = {"Authorization": f"Bearer {self.analyst_token}"}
        
        # 1. Manual Indexing (already auto-indexed on upload, but testing endpoint)
        response = self.client.post(
            "/rag/index-document",
            json={"document_id": self.test_doc_id},
            headers=headers
        )
        self.assertEqual(response.status_code, 200)
        index_res = response.json()
        self.assertEqual(index_res["document_id"], self.test_doc_id)
        self.assertTrue(index_res["num_chunks"] > 0)
        
        # 2. Get Context Chunks
        response = self.client.get(f"/rag/context/{self.test_doc_id}", headers=headers)
        self.assertEqual(response.status_code, 200)
        chunks = response.json()
        self.assertTrue(len(chunks) > 0)
        print(f"Retrieved {len(chunks)} chunks from ChromaDB.")
        
        # Check first chunk structure
        self.assertIn("document", chunks[0])
        self.assertIn("metadata", chunks[0])
        self.assertEqual(chunks[0]["metadata"]["document_id"], self.test_doc_id)
        
        # 3. RAG Semantic Search
        query = "financial risk related to high debt ratio"
        response = self.client.post(
            "/rag/search",
            json={
                "query": query,
                "document_id": self.test_doc_id
            },
            headers=headers
        )
        self.assertEqual(response.status_code, 200)
        search_res = response.json()
        self.assertEqual(search_res["query"], query)
        self.assertIn("answer", search_res)
        self.assertTrue(len(search_res["relevant_chunks"]) > 0)
        
        print("\nRAG ANSWER:\n", search_res["answer"])
        print("\nRELEVANT CHUNKS RETRIEVED:")
        for idx, rc in enumerate(search_res["relevant_chunks"]):
            print(f"{idx+1}. [Page {rc['page']}] Score: {rc['score']:.4f} - {rc['chunk_text'][:120]}...")

    def test_05_client_access_control(self):
        print("\n--- Testing Client Access Control (RBAC) ---")
        
        # Login as a Client (seeded default client user)
        response = self.client.post(
            "/auth/login",
            data={
                "username": "client",
                "password": "client123"
            }
        )
        self.assertEqual(response.status_code, 200)
        client_token = response.json()["access_token"]
        client_headers = {"Authorization": f"Bearer {client_token}"}
        
        # Client should be allowed to view documents
        response = self.client.get("/documents", headers=client_headers)
        self.assertEqual(response.status_code, 200)
        
        # Client should be allowed to perform RAG searches
        response = self.client.post(
            "/rag/search",
            json={"query": "office lease contract cost"},
            headers=client_headers
        )
        self.assertEqual(response.status_code, 200)
        
        # Client should NOT be allowed to upload documents
        with open(self.test_pdf_path, "rb") as f:
            response = self.client.post(
                "/documents/upload",
                data={
                    "title": "Client Unauthorized Upload",
                    "company_name": "Client",
                    "document_type": "contract"
                },
                files={"file": ("test_report.pdf", f, "application/pdf")},
                headers=client_headers
            )
        self.assertEqual(response.status_code, 403) # Forbidden
        
        # Client should NOT be allowed to delete documents
        response = self.client.delete(f"/documents/{self.test_doc_id}", headers=client_headers)
        self.assertEqual(response.status_code, 403) # Forbidden

if __name__ == "__main__":
    unittest.main()
