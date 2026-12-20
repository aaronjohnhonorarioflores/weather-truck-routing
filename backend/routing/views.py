import logging

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .planner import plan_trip
from .serializers import PlanRequestSerializer
from .services.geocode import GeocodeError
from .services.routing import RoutingError
from .services.weather import WeatherError

log = logging.getLogger(__name__)


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


@api_view(["POST"])
def plan(request):
    serializer = PlanRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    try:
        result = plan_trip(
            origin=data["origin"],
            destination=data["destination"],
            departure=data["departure"],
            load_lb=data["load_lb"],
            interval_miles=float(data["interval_miles"]),
        )
    except GeocodeError as e:
        return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
    except (RoutingError, WeatherError) as e:
        return Response({"error": str(e)}, status=status.HTTP_502_BAD_GATEWAY)
    except Exception:  # noqa: BLE001 - surface a clean message, log the detail
        log.exception("Unexpected error while planning trip")
        return Response(
            {"error": "An unexpected error occurred while planning the trip."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    return Response(result)
