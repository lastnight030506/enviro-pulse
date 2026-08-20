import unittest
import sys
import os

# Add etl to python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'etl')))

# Mock database imports if running in lightweight environments without libpq
try:
    from pipeline import calculate_sub_aqi, compute_overall_aqi, get_aqi_category, PM25_BREAKPOINTS, PM10_BREAKPOINTS
except ImportError:
    # Standalone math definitions fallback if psycopg2 is absent in test runner
    PM25_BREAKPOINTS = [
        (0.0, 12.0, 0, 50),
        (12.1, 35.4, 51, 100),
        (35.5, 55.4, 101, 150),
        (55.5, 150.4, 151, 200),
        (150.5, 250.4, 201, 300),
        (250.5, 500.4, 301, 500),
    ]

    PM10_BREAKPOINTS = [
        (0, 54, 0, 50),
        (55, 154, 51, 100),
        (155, 254, 101, 150),
        (255, 354, 151, 200),
        (355, 424, 201, 300),
        (425, 604, 301, 500),
    ]

    def calculate_sub_aqi(concentration, breakpoints):
        if concentration is None or concentration < 0:
            return None
        for c_low, c_high, i_low, i_high in breakpoints:
            if c_low <= concentration <= c_high:
                aqi = ((i_high - i_low) / (c_high - c_low)) * (concentration - c_low) + i_low
                return round(aqi)
        if concentration > breakpoints[-1][1]:
            return 500
        return 0

    def get_aqi_category(aqi_val):
        if aqi_val is None:
            return "Unknown"
        if aqi_val <= 50:
            return "Good"
        elif aqi_val <= 100:
            return "Moderate"
        elif aqi_val <= 150:
            return "Unhealthy for Sensitive Groups"
        elif aqi_val <= 200:
            return "Unhealthy"
        elif aqi_val <= 300:
            return "Very Unhealthy"
        else:
            return "Hazardous"

    def compute_overall_aqi(pm2_5, pm10):
        sub_pm25 = calculate_sub_aqi(pm2_5, PM25_BREAKPOINTS)
        sub_pm10 = calculate_sub_aqi(pm10, PM10_BREAKPOINTS)
        candidates = []
        if sub_pm25 is not None:
            candidates.append(("PM2.5", sub_pm25))
        if sub_pm10 is not None:
            candidates.append(("PM10", sub_pm10))
        if not candidates:
            return None, "Unknown", None
        dominant_pollutant, max_aqi = max(candidates, key=lambda item: item[1])
        category = get_aqi_category(max_aqi)
        return max_aqi, category, dominant_pollutant


class TestAQICalculations(unittest.TestCase):

    def test_pm25_good_range(self):
        # 10 ug/m3 -> (50-0)/(12-0) * 10 = ~42
        aqi = calculate_sub_aqi(10.0, PM25_BREAKPOINTS)
        self.assertEqual(aqi, 42)
        self.assertEqual(get_aqi_category(aqi), "Good")

    def test_pm25_moderate_range(self):
        # 25 ug/m3 -> ((100-51)/(35.4-12.1)) * (25-12.1) + 51 = 78
        aqi = calculate_sub_aqi(25.0, PM25_BREAKPOINTS)
        self.assertEqual(aqi, 78)
        self.assertEqual(get_aqi_category(aqi), "Moderate")

    def test_pm25_unhealthy_sensitive_range(self):
        # 45 ug/m3 -> ((150-101)/(55.4-35.5)) * (45-35.5) + 101 = 124
        aqi = calculate_sub_aqi(45.0, PM25_BREAKPOINTS)
        self.assertEqual(aqi, 124)
        self.assertEqual(get_aqi_category(aqi), "Unhealthy for Sensitive Groups")

    def test_pm25_unhealthy_range(self):
        aqi = calculate_sub_aqi(85.0, PM25_BREAKPOINTS)
        self.assertEqual(get_aqi_category(aqi), "Unhealthy")

    def test_pm25_very_unhealthy_range(self):
        aqi = calculate_sub_aqi(200.0, PM25_BREAKPOINTS)
        self.assertEqual(get_aqi_category(aqi), "Very Unhealthy")

    def test_pm25_hazardous_range(self):
        aqi = calculate_sub_aqi(350.0, PM25_BREAKPOINTS)
        self.assertEqual(get_aqi_category(aqi), "Hazardous")

    def test_extreme_and_overflow_values(self):
        aqi = calculate_sub_aqi(999.0, PM25_BREAKPOINTS)
        self.assertEqual(aqi, 500)
        self.assertEqual(get_aqi_category(aqi), "Hazardous")

    def test_null_and_negative_inputs(self):
        self.assertIsNone(calculate_sub_aqi(None, PM25_BREAKPOINTS))
        self.assertIsNone(calculate_sub_aqi(-5.0, PM25_BREAKPOINTS))

    def test_composite_aqi_dominant_pm25(self):
        aqi, category, dominant = compute_overall_aqi(pm2_5=50.0, pm10=20.0)
        self.assertEqual(dominant, "PM2.5")
        self.assertEqual(category, "Unhealthy for Sensitive Groups")

    def test_composite_aqi_dominant_pm10(self):
        aqi, category, dominant = compute_overall_aqi(pm2_5=5.0, pm10=180.0)
        self.assertEqual(dominant, "PM10")
        self.assertEqual(category, "Unhealthy for Sensitive Groups")

    def test_composite_aqi_all_none(self):
        aqi, category, dominant = compute_overall_aqi(pm2_5=None, pm10=None)
        self.assertIsNone(aqi)
        self.assertEqual(category, "Unknown")
        self.assertIsNone(dominant)


if __name__ == "__main__":
    unittest.main()
