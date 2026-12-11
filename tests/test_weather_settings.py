from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.core.infra.settings import WeatherSettings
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
        assert (result["latitude"], result["longitude"]) == (51.5, -0.1)
        assert save.call_args.args[0]["weather"]["longitude"] == -0.1
        session.reconfigure_weather({"sync_enabled": True})
        provider.current.assert_called_once_with(
            51.5, -0.1, units="metric", location_label="London",
        )
        geocoder.resolve.return_value = None
        session.reconfigure_weather({"location_name": "Unresolved place"})
        assert session._weather_home() is None
        assert provider.current.call_count == 1
        session.reconfigure_weather({"latitude": -33.87654, "longitude": 151.21345})
        assert session._weather_home()[:2] == (-33.9, 151.2)
