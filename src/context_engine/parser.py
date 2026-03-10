"""
Response parser: detect which provided context was actually used by the model.
"""

import re

from context_engine.models import ContextPack, UsageReport


class ResponseParser:
    """
    Parses model responses to determine which context was actually used.
    """

    def parse_response(self, response: str, provided_context: ContextPack) -> UsageReport:
        """
        Analyze the model's response to determine what context it used.

        Signals that context was used:
        - File path mentioned in response
        - Function/class names from that file appear in response
        - Code from that file is referenced or modified
        - Diff output touches that file

        Signals that context was ignored:
        - File never referenced
        """
        report = UsageReport()
        if not response or not provided_context.items:
            for item in provided_context.items:
                report.file_used[item.file_path] = False
            return report

        response_lower = response.lower()
        # Normalize paths: both full and relative might appear
        for item in provided_context.items:
            path = item.file_path
            # Path mentioned literally (relative or basename)
            base = path.split("/")[-1].split("\\")[-1]
            path_mentioned = path in response or base in response
            # Symbol from this item mentioned
            symbol_mentioned = False
            if item.symbol_name and item.symbol_name in response:
                symbol_mentioned = True
            # Code block that references this file
            in_code_block = f"```" in response and (path in response or base in response)
            # Diff-style mention
            diff_style = re.search(r"[\+\-]\s*.*" + re.escape(base), response) or re.search(
                r"diff.*" + re.escape(base), response_lower
            )
            was_used = path_mentioned or symbol_mentioned or in_code_block or bool(diff_style)
            report.file_used[path] = was_used

        # Ensure every provided file is in the report
        for item in provided_context.items:
            if item.file_path not in report.file_used:
                report.file_used[item.file_path] = False

        return report

    def update_relevance_scores(self, usage_report: UsageReport, scorer: "RelevanceScorer") -> None:
        """Feed usage data back into the relevance scorer."""
        for file_path, was_used in usage_report.items():
            scorer.record_usage(file_path, was_used)
