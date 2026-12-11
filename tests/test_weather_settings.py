from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from app.core.infra.settings import WeatherSettings, _parse_weather_settings
from app.core.session.weather_mixin import WeatherMixin


def test_home_location_save_refresh_and_unresolved_replacement():
    session = WeatherMixin()
    session._settings = SimpleNamespace(
        weather=WeatherSettings(), agent=SimpleNamespace(weather_sync_enabled=False),
    )
    session._chat_db = Mock()
    session._chat_db.kv_get.return_value = None
    geocoder = Mock()
    geocoder.resolve.return_value = SimpleNamespace(
        latitude=51.50741, longitude=-0.12781, label="London",
    )
    provider = Mock()
    provider.current.return_value.to_dict.return_value = {"location_label": "London"}
    with (
        patch("app.core.session.weather_mixin.build_geocoder", return_value=geocoder),
        patch("app.core.session.weather_mixin.build_weather_provider", return_value=provider),
        patch("app.core.session.weather_mixin.persist_user_overrides") as save,
    ):
        result = session.reconfigure_weather({"location_name": "London"})
        geocoder.resolve.assert_called_once_with("London")
        provider.current.assert_not_called()
        point = (51.50741, -0.12781)
        assert not result["round_coordinates"]
        assert (result["latitude"], result["longitude"]) == point
        session.reconfigure_weather({"sync_enabled": True})
        provider.current.assert_called_once_with(
            *point, units="metric", location_label="London",
        )
        rounded = session.reconfigure_weather({"round_coordinates": True})
        assert (rounded["latitude"], rounded["longitude"]) == (51.5, -0.1)
        provider.current.assert_called_with(51.5, -0.1, units="metric", location_label="London")
        persisted = save.call_args.args[0]["weather"]
        assert persisted["round_coordinates"] and persisted["longitude"] == point[1]
        session._settings.weather = _parse_weather_settings(persisted)
        assert session._weather_home()[:2] == (51.5, -0.1)
        session.reconfigure_weather({"round_coordinates": False})
        provider.current.assert_called_with(*point, units="metric", location_label="London")
        geocoder.resolve.assert_called_once_with("London")

        # A PR5 save may contain only one decimal. Re-resolve the same city on request.
        session._settings.weather = WeatherSettings(
            location_name="London", latitude=51.5, longitude=-0.1,
        )
        geocoder.resolve.return_value = None
        with pytest.raises(ValueError, match="saved coordinates have been kept"):
            session.reconfigure_weather({"location_name": "London"})
        assert session._weather_home()[:2] == (51.5, -0.1)
        geocoder.resolve.return_value = SimpleNamespace(
            latitude=point[0], longitude=point[1], label="London",
        )
        session.reconfigure_weather({"location_name": "London"})
        assert session._weather_home()[:2] == point
        provider.current.reset_mock()
        geocoder.resolve.return_value = None
        session.reconfigure_weather({"location_name": "Unresolved place"})
        assert session._weather_home() is None
        provider.current.assert_not_called()
        session.reconfigure_weather({"latitude": -33.87654, "longitude": 151.21345})
        assert session._weather_home()[:2] == (-33.87654, 151.21345)
