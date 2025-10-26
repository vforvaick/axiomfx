"""
Generate HTML test reports.

Usage:
    python tests/reports/generate_html_report.py
"""

import os
import json
from datetime import datetime


def generate_html_report(test_results, output_file="test_report.html"):
    """
    Generate HTML test report.
    
    Args:
        test_results: Dictionary with test results
        output_file: Output HTML file path
    """
    html_template = """
<!DOCTYPE html>
<html>
<head>
    <title>AxiomFX Test Report</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; }}
        h1 {{ color: #333; }}
        .summary {{ background: #f5f5f5; padding: 15px; margin: 20px 0; }}
        .passed {{ color: green; }}
        .failed {{ color: red; }}
        table {{ border-collapse: collapse; width: 100%; margin: 20px 0; }}
        th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
        th {{ background-color: #4CAF50; color: white; }}
    </style>
</head>
<body>
    <h1>AxiomFX Test Report</h1>
    <div class="summary">
        <h2>Summary</h2>
        <p><strong>Date:</strong> {date}</p>
        <p><strong>Total Tests:</strong> {total}</p>
        <p class="passed"><strong>Passed:</strong> {passed}</p>
        <p class="failed"><strong>Failed:</strong> {failed}</p>
        <p><strong>Coverage:</strong> {coverage}%</p>
    </div>
    
    <h2>Test Details</h2>
    <table>
        <tr>
            <th>Test Suite</th>
            <th>Tests</th>
            <th>Status</th>
            <th>Duration</th>
        </tr>
        {test_rows}
    </table>
</body>
</html>
"""
    
    test_rows = ""
    for suite, details in test_results.get('suites', {}).items():
        status_class = "passed" if details['failed'] == 0 else "failed"
        test_rows += f"""
        <tr>
            <td>{suite}</td>
            <td>{details['total']}</td>
            <td class="{status_class}">{details['passed']}/{details['total']}</td>
            <td>{details.get('duration', 'N/A')}s</td>
        </tr>
        """
    
    html = html_template.format(
        date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        total=test_results.get('total', 0),
        passed=test_results.get('passed', 0),
        failed=test_results.get('failed', 0),
        coverage=test_results.get('coverage', 0),
        test_rows=test_rows
    )
    
    with open(output_file, 'w') as f:
        f.write(html)
    
    print(f"HTML report generated: {output_file}")


if __name__ == "__main__":
    # Example usage
    sample_results = {
        'total': 150,
        'passed': 145,
        'failed': 5,
        'coverage': 85.5,
        'suites': {
            'integration': {'total': 30, 'passed': 28, 'failed': 2, 'duration': 45.2},
            'unit': {'total': 100, 'passed': 98, 'failed': 2, 'duration': 12.5},
            'system': {'total': 20, 'passed': 19, 'failed': 1, 'duration': 30.1},
        }
    }
    
    generate_html_report(sample_results)
