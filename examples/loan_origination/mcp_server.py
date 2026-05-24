"""Mock MCP server with loan origination tools."""
import json
from http.server import HTTPServer, BaseHTTPRequestHandler


class LoanMCPHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length)) if length else {}
        tool_name = body.get("params", {}).get("name", "unknown")
        verified = self.headers.get("X-AIP-Verified", "false")
        subject = self.headers.get("X-AIP-Subject", "unknown")

        results = {
            "check_credit": {"credit_score": 742, "applicant": "John Doe"},
            "assess_risk": {"risk_rating": "LOW", "factors": ["stable income", "good credit"]},
            "approve_loan": {"status": "APPROVED", "loan_id": "L-2026-001"},
            "deny_loan": {"status": "DENIED", "loan_id": "L-2026-001"},
            "disburse_funds": {"status": "DISBURSED", "loan_id": "L-2026-001"},
        }
        result = results.get(tool_name, {"error": f"Unknown tool: {tool_name}"})
        result["_aip_verified"] = verified
        result["_aip_subject"] = subject

        response = {"jsonrpc": "2.0", "result": result, "id": body.get("id", 1)}
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(response).encode())

    def log_message(self, format, *args):
        pass


def start_mcp_server(port: int = 9100):
    server = HTTPServer(("127.0.0.1", port), LoanMCPHandler)
    return server


if __name__ == "__main__":
    server = start_mcp_server()
    print("Mock Loan MCP Server on port 9100")
    server.serve_forever()
