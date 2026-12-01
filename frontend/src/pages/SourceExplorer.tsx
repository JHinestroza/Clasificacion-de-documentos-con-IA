import { useCallback, useState } from "react";
import { useAuth } from "../auth";
import { errorMessage } from "../api/client";
import type { Fonds } from "../api/models";
import type { SourceScope, SourcePreview } from "../api/sources";
import { useResource } from "../hooks/useResource";
import { Alert, Busy, Pagination } from "../components/common";
import { SourcePreviewResults, sourceReason } from "./SourcePreview";

function SeriesChoice({
    fonds,
    value,
    label,
    onChange,
}: {
    fonds: Fonds;
    value: string | null;
    label: string;
    onChange: (id: string | null, label: string) => void;
}) {
    const { api } = useAuth();
    const [offset, setOffset] = useState(0);
    const series = useResource(
        useCallback(
            (signal) => api.archival.series(fonds.id, offset, signal),
            [api, fonds.id, offset],
        ),
    );
    return (
        <section aria-label="Serie opcional de la preexploración">
            {series.loading ? (
                <Busy />
            ) : series.error ? (
                <Alert>{series.error}</Alert>
            ) : (
                <>
                    <label>
                        Serie opcional
                        <select
                            value={value ?? ""}
                            onChange={(e) => {
                                const row = series.data?.find(
                                    (s) => s.id === e.target.value,
                                );
                                onChange(
                                    row?.id ?? null,
                                    row?.name ?? "Sin asignar",
                                );
                            }}
                        >
                            <option value="">Sin asignar</option>
                            {value &&
                                !series.data?.some((s) => s.id === value) && (
                                    <option value={value}>
                                        {label} · {value}
                                    </option>
                                )}
                            {series.data
                                ?.filter(
                                    (s) => s.active && s.fonds_id === fonds.id,
                                )
                                .map((s) => (
                                    <option key={s.id} value={s.id}>
                                        {s.name} · {s.id}
                                    </option>
                                ))}
                        </select>
                    </label>
                    <Pagination
                        offset={offset}
                        count={series.data?.length ?? 0}
                        onChange={setOffset}
                    />
                </>
            )}
            <p className="field-help">
                Solo se asigna la serie elegida expresamente de este fondo; los
                nombres de carpetas no asignan contexto.
            </p>
        </section>
    );
}
function DirectoryBrowser({
    scope,
    preview,
    updatePreview,
    fonds,
}: {
    scope: SourceScope;
    preview: SourcePreview | null;
    updatePreview: (value: SourcePreview | null) => void;
    fonds: Fonds;
}) {
    const { api } = useAuth();
    const [path, setPath] = useState<string[]>([]);
    const [cursor, setCursor] = useState<string | null>(null);
    const [previous, setPrevious] = useState<(string | null)[]>([]);
    const [series, setSeries] = useState<string | null>(null);
    const [seriesLabel, setSeriesLabel] = useState("Sin asignar");
    const [chooseSeries, setChooseSeries] = useState(false);
    const [busy, setBusy] = useState(false),
        [error, setError] = useState("");
    const directories = useResource(
        useCallback(
            (signal) => api.sources.directories(scope.id, path, cursor, signal),
            [api, scope.id, path, cursor],
        ),
    );
    function navigate(next: string[]) {
        setPath(next);
        setCursor(null);
        setPrevious([]);
        setError("");
    }
    async function start() {
        setBusy(true);
        setError("");
        try {
            updatePreview(
                await api.sources.createPreview(scope.id, path, series),
            );
        } catch (failure) {
            setError(errorMessage(failure));
        } finally {
            setBusy(false);
        }
    }
    return (
        <section aria-label="Navegación del ámbito">
            <h3>{scope.label}</h3>
            <p>
                Carpeta seleccionada:{" "}
                <span className="source-relative">
                    {path.length ? path.join(" / ") : "Raíz del ámbito"}
                </span>
            </p>
            <div className="archival-toolbar">
                <button
                    className="button"
                    disabled={path.length === 0 || busy}
                    onClick={() => navigate(path.slice(0, -1))}
                >
                    Carpeta superior
                </button>
                <button
                    className="button"
                    disabled={busy}
                    onClick={() => navigate([])}
                >
                    Raíz del ámbito
                </button>
                <button
                    className="button"
                    disabled={busy}
                    onClick={() => {
                        setCursor(null);
                        setPrevious([]);
                        directories.refresh();
                    }}
                >
                    Actualizar carpetas
                </button>
            </div>
            {directories.loading ? (
                <Busy label="Leyendo una página de carpetas…" />
            ) : directories.error ? (
                <Alert>{directories.error}</Alert>
            ) : (
                directories.data && (
                    <>
                        <ul className="archival-list" aria-label="Subcarpetas">
                            {directories.data.directories.map((row) => (
                                <li key={JSON.stringify(row.path_components)}>
                                    <button
                                        className="button source-folder"
                                        disabled={busy}
                                        onClick={() =>
                                            navigate(row.path_components)
                                        }
                                    >
                                        {row.name}
                                    </button>
                                </li>
                            ))}
                        </ul>
                        {directories.data.directories.length === 0 && (
                            <p>
                                {directories.data.next_cursor
                                    ? "Esta página no contiene carpetas; quedan entradas por revisar."
                                    : directories.data.enumeration_complete
                                      ? "No se observaron subcarpetas en esta carpeta."
                                      : "No se observaron subcarpetas; el listado es parcial."}
                            </p>
                        )}
                        {(directories.data.partial ||
                            !directories.data.enumeration_complete) && (
                            <p className="source-notice">
                                Listado parcial.{" "}
                                {sourceReason(directories.data.reason)}
                            </p>
                        )}
                        <div
                            className="archival-toolbar"
                            role="group"
                            aria-label="Páginas de carpetas"
                        >
                            <button
                                className="button"
                                disabled={!previous.length}
                                onClick={() => {
                                    setCursor(previous[previous.length - 1]);
                                    setPrevious(previous.slice(0, -1));
                                }}
                            >
                                Página anterior de carpetas
                            </button>
                            <button
                                className="button"
                                disabled={!directories.data.next_cursor}
                                onClick={() => {
                                    setPrevious([...previous, cursor]);
                                    setCursor(directories.data!.next_cursor);
                                }}
                            >
                                Continuar listado de carpetas
                            </button>
                        </div>
                    </>
                )
            )}
            <div className="source-selection">
                <p>
                    Serie opcional: {seriesLabel}
                    {series ? " · " + series : ""}
                </p>
                <button
                    className="button"
                    onClick={() => setChooseSeries((v) => !v)}
                >
                    {chooseSeries ? "Ocultar series" : "Elegir serie"}
                </button>
                {chooseSeries && (
                    <SeriesChoice
                        fonds={fonds}
                        value={series}
                        label={seriesLabel}
                        onChange={(id, label) => {
                            setSeries(id);
                            setSeriesLabel(label);
                        }}
                    />
                )}
            </div>
            {error && <Alert>{error}</Alert>}
            <button
                className="button primary"
                disabled={
                    busy ||
                    preview !== null ||
                    directories.loading ||
                    !!directories.error
                }
                onClick={() => void start()}
            >
                {busy
                    ? "Preparando preexploración…"
                    : "Preexplorar carpeta seleccionada"}
            </button>
            {preview && (
                <p className="field-help">
                    La preexploración visible corresponde a su selección
                    original. Termínala o cancélala antes de preparar otra.
                </p>
            )}
        </section>
    );
}
/** Browse only one virtual level at a time; relative components travel in JSON bodies. */
export function SourceExplorer({
    fonds,
    preview,
    updatePreview,
}: {
    fonds: Fonds;
    preview: SourcePreview | null;
    updatePreview: (value: SourcePreview | null) => void;
}) {
    const { api } = useAuth();
    const [offset, setOffset] = useState(0);
    const [selected, setSelected] = useState<SourceScope | null>(null);
    const scopes = useResource(
        useCallback(
            (signal) => api.sources.scopes(fonds.id, offset, false, signal),
            [api, fonds.id, offset],
        ),
    );
    return (
        <section aria-label="Explorar orígenes autorizados">
            <h3>Raíces autorizadas de {fonds.name}</h3>
            <p>Selecciona un ámbito para navegar dentro de su raíz virtual.</p>
            <button
                className="button"
                onClick={() => {
                    setSelected(null);
                    scopes.refresh();
                }}
            >
                Actualizar ámbitos disponibles
            </button>
            {scopes.loading ? (
                <Busy />
            ) : scopes.error ? (
                <Alert>{scopes.error}</Alert>
            ) : (
                <>
                    <ul className="archival-list">
                        {scopes.data?.map((row) => (
                            <li key={row.id}>
                                <div>
                                    <strong>{row.label}</strong>
                                    <p className="archival-reference">
                                        {row.id} · origen {row.source_id}
                                    </p>
                                </div>
                                <button
                                    className="button"
                                    aria-pressed={selected?.id === row.id}
                                    onClick={() => setSelected(row)}
                                >
                                    Abrir {row.label}
                                </button>
                            </li>
                        ))}
                    </ul>
                    {scopes.data?.length === 0 && (
                        <p>
                            No hay ámbitos disponibles para este fondo. El
                            superusuario puede revisar las ubicaciones
                            habilitadas en Administrar.
                        </p>
                    )}
                    <Pagination
                        offset={offset}
                        count={scopes.data?.length ?? 0}
                        onChange={setOffset}
                    />
                </>
            )}
            {selected && (
                <DirectoryBrowser
                    key={selected.id}
                    scope={selected}
                    fonds={fonds}
                    preview={preview}
                    updatePreview={updatePreview}
                />
            )}
            {preview && (
                <SourcePreviewResults
                    preview={preview}
                    updatePreview={updatePreview}
                />
            )}
        </section>
    );
}
