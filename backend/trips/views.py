from django.http import JsonResponse
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .serializers import HeatmapSerializer, PlanSerializer
from .services.geocoding import search_places
from .services.planner import build_heatmap, build_plan


def health(_request):
    return JsonResponse({"status": "ok"})


class PlacesView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "places"

    def get(self, request):
        query = request.query_params.get("q", "").strip()[:120]
        return Response({"places": search_places(query) if len(query) >= 3 else []})


class PlanView(APIView):
    """Three routes with checkpoints, risk and a recommendation."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "plan"

    def post(self, request):
        form = PlanSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        return Response(build_plan(**form.validated_data))


class HeatmapView(APIView):
    """48 hours of risk shading for the corridor points returned with a plan."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "heatmap"

    def post(self, request):
        form = HeatmapSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        return Response(build_heatmap(**form.validated_data))
