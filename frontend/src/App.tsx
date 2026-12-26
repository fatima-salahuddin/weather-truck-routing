import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, createPlan, fetchHeatmap } from "./api";
import { Checkpoints } from "./components/Checkpoints";
import { ForecastBar } from "./components/ForecastBar";
import { RouteMap } from "./components/RouteMap";
import { RouteOptions } from "./components/RouteOptions";
import { TripForm } from "./components/TripForm";
import { About } from "./components/About";
import type { HeatLayer, Heatmap, Plan, TripInput } from "./types";

const message = (error: unknown) =>
  error instanceof Error ? error.message : "Something went wrong. Please try again.";

export function App() {
  const [plan, setPlan] = useState<Plan | null>(null);
  const [planning, setPlanning] = useState(false);
  const [planError, setPlanError] = useState<ApiError | null>(null);
  const [heatmap, setHeatmap] = useState<Heatmap | null>(null);
  const [heatError, setHeatError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [activeStop, setActiveStop] = useState<number | null>(null);
  const [hour, setHour] = useState(0);
  const [layer, setLayer] = useState<HeatLayer>("all");
  const request = useRef<AbortController | null>(null);

  const loadHeatmap = useCallback(async (forPlan: Plan, signal: AbortSignal) => {
    setHeatError(null);
    try {
      const result = await fetchHeatmap(forPlan, signal);
      if (!signal.aborted) setHeatmap(result);
    } catch (error) {
      if (!signal.aborted) setHeatError(message(error));
    }
  }, []);

  // Routes are shown as soon as they are ready; the heatmap follows on its own.
  const submit = useCallback(
    async (trip: TripInput) => {
      request.current?.abort();
      const controller = new AbortController();
      request.current = controller;
      setPlanning(true);
      setPlanError(null);
      try {
        const next = await createPlan(trip, controller.signal);
        if (controller.signal.aborted) return;
        setHeatmap(null);
        setPlan(next);
        setSelectedId(next.recommendation.route_id);
        setActiveStop(null);
        setHour(0);
        void loadHeatmap(next, controller.signal);
      } catch (error) {
        if (!controller.signal.aborted) {
          setPlanError(error instanceof ApiError ? error : new ApiError(message(error)));
        }
      } finally {
        if (!controller.signal.aborted) setPlanning(false);
      }
    },
    [loadHeatmap],
  );

  useEffect(() => () => request.current?.abort(), []);

  const selectRoute = useCallback((id: string) => {
    setSelectedId(id);
    setActiveStop(null);
  }, []);

  /** Choosing a checkpoint also moves the forecast to the hour the truck gets there. */
  const selectStop = useCallback(
    (routeId: string, index: number) => {
      setSelectedId(routeId);
      setActiveStop(index);
      const stop = plan?.routes.find((r) => r.id === routeId)?.checkpoints[index];
      if (stop && stop.hour <= 48) setHour(stop.hour);
    },
    [plan],
  );

  const route = plan?.routes.find((r) => r.id === selectedId) ?? null;

  return (
    <div className="layout">
      <aside className="panel">
        <header className="masthead">
          <h1>Weather-aware truck routing</h1>
          <About />
        </header>
        <TripForm onSubmit={submit} busy={planning} error={planError} />
        <div aria-live="polite" className="results">
          {planning ? (
            <PlanSkeleton />
          ) : (
            plan &&
            route && (
              <>
                <RouteOptions plan={plan} selectedId={route.id} onSelect={selectRoute} />
                <Checkpoints route={route} activeStop={activeStop} onSelect={selectStop} />
              </>
            )
          )}
        </div>
      </aside>
      <main className="stage">
        <RouteMap
          plan={plan}
          heatmap={heatmap}
          selectedId={selectedId}
          activeStop={activeStop}
          hour={hour}
          layer={layer}
          onSelectRoute={selectRoute}
          onSelectStop={selectStop}
        />
        {plan && (
          <ForecastBar
            plan={plan}
            ready={heatmap !== null}
            error={heatError}
            hour={hour}
            layer={layer}
            onHour={setHour}
            onLayer={setLayer}
            onRetry={() => request.current && loadHeatmap(plan, request.current.signal)}
          />
        )}
      </main>
    </div>
  );
}

function PlanSkeleton() {
  return (
    <div className="skeleton" role="status">
      <p>Finding routes and checking the forecast along each one</p>
      <div className="bone bone-tall" />
      <div className="bone" />
      <div className="bone" />
      <div className="bone" />
    </div>
  );
}
