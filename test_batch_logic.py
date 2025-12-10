import unittest
from unittest.mock import MagicMock, patch
import json
from extractor_engine import extract_batch_specs

class TestBatchExtraction(unittest.TestCase):
    @patch('extractor_engine.gemini_model')
    def test_extract_batch_specs_success(self, mock_model):
        # Mock response
        mock_response = MagicMock()
        expected_json = {
            "http://url1.com": {"value": "150mm"},
            "http://url2.com": {"value": "Not Found"}
        }
        mock_response.text = json.dumps(expected_json)
        mock_model.generate_content.return_value = mock_response

        # Input data
        texts_map = {
            "http://url1.com": "The ground clearance is 150mm.",
            "http://url2.com": "No info here."
        }
        
        # Call function
        result = extract_batch_specs(texts_map, "TestCar", "ground_clearance")
        
        # Assertions
        self.assertEqual(result, expected_json)
        
        # Verify prompt construction (basic check)
        args, _ = mock_model.generate_content.call_args
        prompt = args[0]
        self.assertIn("http://url1.com", prompt)
        self.assertIn("http://url2.com", prompt)
        self.assertIn("The ground clearance is 150mm.", prompt)

    @patch('extractor_engine.gemini_model')
    def test_extract_batch_specs_quota_hit(self, mock_model):
        # Simulate ResourceExhausted exception
        from google.api_core.exceptions import ResourceExhausted
        mock_model.generate_content.side_effect = ResourceExhausted("Quota exceeded")

        texts_map = {"http://url1.com": "text"}
        result = extract_batch_specs(texts_map, "TestCar", "spec")
        
        self.assertEqual(result, "QUOTA_HIT")

if __name__ == '__main__':
    unittest.main()
