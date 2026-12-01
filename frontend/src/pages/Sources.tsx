import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import { useAuth } from "../auth";
import { ApiError, errorMessage } from "../api/client";
import type { Fonds } from "../api/models";
import type {
    Source,
    SourceBinding,
    ScopeDetail,
    SourceScope,
    SourcePreview,
} from "../api/sources";
import { useResource } from "../hooks/useResource";
import { Alert, Busy, Modal, Pagination } from "../components/common";
import { SourceExplorer } from "./SourceExplorer";

function editError(error: unknown): string {
    return error instanceof ApiError && error.status === 409
        ? "El estado cambió. Conservamos tu borrador; cancela la edición y actualiza el catálogo antes de volver a guardarlo."
        : errorMessage(error);
}
function SourceForm({
    current,
    bindings,
    done,
    cancel,
}: {
    current: Source | null;
    bindings: SourceBinding[];
    done: () => void;
    cancel: () => void;
}) {
    const { api } = useAuth();
    const [label, setLabel] = useState(current?.label ?? "");
    const [binding, setBinding] = useState(current?.binding_ref ?? "");
    const [active, setActive] = useState(current?.active ?? true);
    const [reason, setReason] = useState("");
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        setBusy(true);
        setError("");
        try {
            if (current)
                await api.sources.reviseSource(
                    current,
                    label,
                    binding,
                    active,
                    reason,
                );
            else await api.sources.createSource(label, binding, reason);
            done();
        } catch (failure) {
            setError(editError(failure));
        } finally {
            setBusy(false);
        }
    }
    return (
        <form
            className="archival-form"
            onSubmit={(event) => void submit(event)}
        >
            <h4>{current ? "Revisar origen" : "Registrar origen"}</h4>
            {error && <Alert>{error}</Alert>}
            <fieldset disabled={busy}>
                <label>
                    Nombre del origen
                    <input
                        required
                        maxLength={100}
                        value={label}
                        onChange={(e) => setLabel(e.target.value)}
                    />
                </label>
                <label>
                    Ubicación habilitada
                    <select
                        required
                        value={binding}
                        onChange={(e) => setBinding(e.target.value)}
                    >
                        <option value="">Selecciona una ubicación</option>
                        {current &&
                            !bindings.some(
                                (b) => b.binding_ref === current.binding_ref,
                            ) && (
                                <option value={current.binding_ref}>
                                    {current.binding_ref} · no disponible
                                </option>
                            )}
                        {bindings.map((b) => (
                            <option key={b.binding_ref} value={b.binding_ref}>
                                {b.binding_ref} · revisión {b.revision}
                            </option>
                        ))}
                    </select>
                </label>
                {current && (
                    <label className="checkbox-label">
                        <input
                            type="checkbox"
                            checked={active}
                            onChange={(e) => setActive(e.target.checked)}
                        />
                        Origen activo
                    </label>
                )}
                <label>
                    Motivo del cambio
                    <textarea
                        required
                        minLength={3}
                        maxLength={500}
                        value={reason}
                        onChange={(e) => setReason(e.target.value)}
                    />
                </label>
                <div className="archival-toolbar">
                    <button className="button primary" type="submit">
                        Guardar origen
                    </button>
                    <button className="button" type="button" onClick={cancel}>
                        Cancelar edición
                    </button>
                </div>
            </fieldset>
        </form>
    );
}
function ScopeForm({
    fonds,
    source,
    current,
    done,
    cancel,
}: {
    fonds: Fonds;
    source: Source | null;
    current: ScopeDetail | null;
    done: () => void;
    cancel: () => void;
}) {
    const { api } = useAuth();
    const [label, setLabel] = useState(current?.label ?? "");
    const [prefix, setPrefix] = useState(
        current?.prefix_components.join("/") ?? "",
    );
    const [confirmed, setConfirmed] = useState(
        current?.code_convention === "filename_v1",
    );
    const [active, setActive] = useState(current?.active ?? true);
    const [reason, setReason] = useState("");
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        setBusy(true);
        setError("");
        const input = {
            label,
            prefix_components: prefix === "" ? [] : prefix.split("/"),
            code_convention: confirmed
                ? ("filename_v1" as const)
                : ("not_checked" as const),
            reason,
        };
        try {
            if (current) await api.sources.reviseScope(current, input, active);
            else if (source)
                await api.sources.createScope(fonds.id, source.id, input);
            done();
        } catch (failure) {
            setError(editError(failure));
        } finally {
            setBusy(false);
        }
    }
    return (
        <form
            className="archival-form"
            onSubmit={(event) => void submit(event)}
        >
            <h4>
                {current ? "Revisar ámbito" : "Crear ámbito para " + fonds.name}
            </h4>
            <p>
                Origen: {source?.label ?? current?.source_id}. Fondo:{" "}
                {fonds.name}.
            </p>
            {error && <Alert>{error}</Alert>}
            <fieldset disabled={busy}>
                <label>
                    Nombre del ámbito
                    <input
                        required
                        maxLength={100}
                        value={label}
                        onChange={(e) => setLabel(e.target.value)}
                    />
                </label>
                <label>
                    Prefijo relativo
                    <input
                        value={prefix}
                        onChange={(e) => setPrefix(e.target.value)}
                        aria-describedby="source-prefix-help"
                    />
                </label>
                <p id="source-prefix-help" className="field-help">
                    Subcarpetas separadas por /. Déjalo vacío para usar la raíz
                    del origen. Los espacios, mayúsculas y ceros se conservan.
                </p>
                <label className="checkbox-label">
                    <input
                        type="checkbox"
                        checked={confirmed}
                        onChange={(e) => setConfirmed(e.target.checked)}
                    />
                    Confirmo que los nombres de PDF cumplen la convención de
                    códigos aprobada.
                </label>
                {!confirmed && (
                    <p className="field-help">
                        Los códigos y sus posibles duplicados quedarán sin
                        comprobar.
                    </p>
                )}
                {current && (
                    <label className="checkbox-label">
                        <input
                            type="checkbox"
                            checked={active}
                            onChange={(e) => setActive(e.target.checked)}
                        />
                        Ámbito activo
                    </label>
                )}
                <label>
                    Motivo del cambio
                    <textarea
                        required
                        minLength={3}
                        maxLength={500}
                        value={reason}
                        onChange={(e) => setReason(e.target.value)}
                    />
                </label>
                <div className="archival-toolbar">
                    <button className="button primary" type="submit">
                        Guardar ámbito
                    </button>
                    <button className="button" type="button" onClick={cancel}>
                        Cancelar edición
                    </button>
                </div>
            </fieldset>
        </form>
    );
}
function ScopeEditor({
    id,
    fonds,
    done,
    cancel,
}: {
    id: string;
    fonds: Fonds;
    done: () => void;
    cancel: () => void;
}) {
    const { api } = useAuth();
    const detail = useResource(
        useCallback((signal) => api.sources.scope(id, signal), [api, id]),
    );
    return detail.loading ? (
        <Busy label="Cargando el ámbito vigente…" />
    ) : detail.error ? (
        <>
            <Alert>{detail.error}</Alert>
            <button className="button" onClick={cancel}>
                Cancelar edición
            </button>
        </>
    ) : detail.data ? (
        <ScopeForm
            fonds={fonds}
            source={null}
            current={detail.data}
            done={done}
            cancel={cancel}
        />
    ) : null;
}
function SourceAdministration({
    fonds,
    changed,
}: {
    fonds: Fonds;
    changed: () => void;
}) {
    const { api } = useAuth();
    const [sourceOffset, setSourceOffset] = useState(0),
        [scopeOffset, setScopeOffset] = useState(0);
    const sources = useResource(
        useCallback(
            (signal) => api.sources.sources(sourceOffset, signal),
            [api, sourceOffset],
        ),
    );
    const bindings = useResource(
        useCallback((signal) => api.sources.bindings(signal), [api]),
    );
    const scopes = useResource(
        useCallback(
            (signal) => api.sources.scopes(fonds.id, scopeOffset, true, signal),
            [api, fonds.id, scopeOffset],
        ),
    );
    const [edit, setEdit] = useState<
        | { kind: "source"; value: Source | null }
        | { kind: "scope"; value: SourceScope }
        | { kind: "newScope"; value: Source }
        | null
    >(null);
    function refresh() {
        sources.refresh();
        scopes.refresh();
        bindings.refresh();
        changed();
    }
    function done() {
        setEdit(null);
        refresh();
    }
    return (
        <section aria-label="Administrar orígenes y ámbitos">
            <p>
                Registra únicamente ubicaciones habilitadas y delimita su uso
                dentro de este fondo. Cada cambio conserva su motivo y revisión.
            </p>
            <button
                className="button"
                onClick={refresh}
                disabled={edit !== null}
            >
                Actualizar catálogo
            </button>
            <h3>Orígenes autorizados</h3>
            {bindings.error && <Alert>{bindings.error}</Alert>}
            {bindings.data?.length === 0 && (
                <p>
                    No hay ubicaciones habilitadas. Solicita al responsable de
                    la instalación que habilite una ubicación autorizada.
                </p>
            )}
            <button
                className="button"
                disabled={edit !== null || !bindings.data?.length}
                onClick={() => setEdit({ kind: "source", value: null })}
            >
                Registrar origen
            </button>
            {sources.loading ? (
                <Busy />
            ) : sources.error ? (
                <Alert>{sources.error}</Alert>
            ) : (
                <>
                    <ul className="archival-list">
                        {sources.data?.map((row) => (
                            <li key={row.id}>
                                <div>
                                    <strong>{row.label}</strong>
                                    <p>
                                        {row.active ? "Activo" : "Inactivo"} ·
                                        revisión {row.revision} ·{" "}
                                        <span className="archival-reference">
                                            {row.id}
                                        </span>
                                    </p>
                                    <p>
                                        Ubicación: {row.binding_ref} · revisión{" "}
                                        {row.binding_revision}
                                    </p>
                                </div>
                                <div className="archival-toolbar">
                                    <button
                                        className="button"
                                        disabled={edit !== null}
                                        onClick={() =>
                                            setEdit({
                                                kind: "source",
                                                value: row,
                                            })
                                        }
                                    >
                                        Revisar {row.label}
                                    </button>
                                    <button
                                        className="button"
                                        disabled={edit !== null || !row.active}
                                        onClick={() =>
                                            setEdit({
                                                kind: "newScope",
                                                value: row,
                                            })
                                        }
                                    >
                                        Nuevo ámbito en {row.label}
                                    </button>
                                </div>
                            </li>
                        ))}
                    </ul>
                    {sources.data?.length === 0 && (
                        <p>No hay orígenes registrados.</p>
                    )}
                    <Pagination
                        offset={sourceOffset}
                        count={sources.data?.length ?? 0}
                        onChange={setSourceOffset}
                    />
                </>
            )}
            <h3>Ámbitos de {fonds.name}</h3>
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
                                    <p>
                                        {row.active ? "Activo" : "Inactivo"} ·
                                        revisión {row.revision} ·{" "}
                                        <span className="archival-reference">
                                            {row.id}
                                        </span>
                                    </p>
                                </div>
                                <button
                                    className="button"
                                    disabled={edit !== null}
                                    onClick={() =>
                                        setEdit({ kind: "scope", value: row })
                                    }
                                >
                                    Revisar ámbito {row.label}
                                </button>
                            </li>
                        ))}
                    </ul>
                    {scopes.data?.length === 0 && (
                        <p>No hay ámbitos registrados para este fondo.</p>
                    )}
                    <Pagination
                        offset={scopeOffset}
                        count={scopes.data?.length ?? 0}
                        onChange={setScopeOffset}
                    />
                </>
            )}
            {edit?.kind === "source" && (
                <SourceForm
                    key={edit.value?.id ?? "new"}
                    current={edit.value}
                    bindings={bindings.data ?? []}
                    done={done}
                    cancel={() => setEdit(null)}
                />
            )}
            {edit?.kind === "newScope" && (
                <ScopeForm
                    fonds={fonds}
                    source={edit.value}
                    current={null}
                    done={done}
                    cancel={() => setEdit(null)}
                />
            )}
            {edit?.kind === "scope" && (
                <ScopeEditor
                    id={edit.value.id}
                    fonds={fonds}
                    done={done}
                    cancel={() => setEdit(null)}
                />
            )}
        </section>
    );
}
function AuthorizedSources({
    fonds,
    close,
}: {
    fonds: Fonds;
    close: () => void;
}) {
    const { api } = useAuth();
    const [tab, setTab] = useState("browse");
    const [revision, setRevision] = useState(0);
    const [preview, setPreview] = useState<SourcePreview | null>(null);
    const [closing, setClosing] = useState(false);
    const [error, setError] = useState("");
    async function finish() {
        setClosing(true);
        setError("");
        try {
            if (
                preview &&
                ["ready", "scanning", "paused"].includes(preview.state) &&
                !preview.scan_finished
            )
                await api.sources.cancelPreview(preview.id);
            close();
        } catch (failure) {
            setError(errorMessage(failure));
            setClosing(false);
        }
    }
    return (
        <Modal
            title={"Orígenes y preexploración · " + fonds.name}
            onClose={() => void finish()}
            busy={closing}
        >
            <p>
                Explora metadatos de carpetas autorizadas. La preexploración no
                abre ni valida el contenido PDF, no importa documentos y no
                consume IA.
            </p>
            {error && <Alert>{error}</Alert>}
            <div
                className="archival-toolbar"
                role="group"
                aria-label="Vistas de orígenes"
            >
                <button
                    className="button"
                    aria-pressed={tab === "browse"}
                    onClick={() => setTab("browse")}
                >
                    Explorar
                </button>
                <button
                    className="button"
                    aria-pressed={tab === "manage"}
                    onClick={() => setTab("manage")}
                >
                    Administrar
                </button>
            </div>
            <div hidden={tab !== "browse"}>
                <SourceExplorer
                    fonds={fonds}
                    key={revision}
                    preview={preview}
                    updatePreview={setPreview}
                />
            </div>
            {tab === "manage" && (
                <SourceAdministration
                    fonds={fonds}
                    changed={() => setRevision((v) => v + 1)}
                />
            )}
            <p className="field-help">
                Al cerrar se cancela una preexploración pendiente. Sus
                observaciones se conservan durante el plazo de consulta.
            </p>
        </Modal>
    );
}
/** Kept behind an explicit launch and the non-delegable application superuser role. */
export function SourcesModal({
    fonds,
    close,
}: {
    fonds: Fonds;
    close: () => void;
}) {
    const { user } = useAuth();
    return user?.is_superuser ? (
        <AuthorizedSources fonds={fonds} close={close} />
    ) : null;
}
