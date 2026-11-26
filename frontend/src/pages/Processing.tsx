import { useCallback, useState } from "react";
import "../processing.css";
import type { FormEvent } from "react";
import {
    ArrowUpRight,
    BookOpen,
    FileCheck2,
    FolderInput,
    RefreshCw,
    RotateCcw,
    Settings2,
    Trash2,
} from "lucide-react";
import { useAuth } from "../auth";
import { useResource } from "../hooks/useResource";
import { errorMessage } from "../api/client";
import type { ProfileDefinition, ProcessingFailure } from "../api/processing";
import {
    Alert,
    Busy,
    PageHeading,
    Pagination,
    Modal,
    date,
} from "../components/common";
import { ProfileEditor } from "./ProfileEditor";
import { DocumentModal, processingStates, cause } from "./ProcessingDetail";

function Documents({ fonds }: { fonds: string }) {
    const { api } = useAuth();
    const [offset, setOffset] = useState(0),
        [state, setState] = useState("");
    const [selected, setSelected] = useState("");
    const data = useResource(
        useCallback(
            (signal) => api.processing.documents(fonds, offset, state, signal),
            [api, fonds, offset, state],
        ),
    );
    return (
        <section className="panel metadata-panel">
            <div className="section-heading">
                <div>
                    <h2>Documentos</h2>
                    <p className="muted">
                        Estado actual y metadatos publicados de cada documento.
                    </p>
                </div>
                <button
                    className="button"
                    onClick={data.refresh}
                    disabled={data.loading}
                >
                    <RefreshCw size={16} aria-hidden="true" />
                    Actualizar
                </button>
            </div>
            <div className="metadata-filter">
                <label>
                    Estado del procesamiento
                    <select
                        value={state}
                        onChange={(e) => {
                            setState(e.target.value);
                            setOffset(0);
                        }}
                    >
                        <option value="">Todos los estados</option>
                        {[
                            "succeeded",
                            "queued",
                            "pending_publish",
                            "running",
                            "waiting",
                            "failed",
                            "blocked",
                        ].map((s) => (
                            <option value={s} key={s}>
                                {processingStates[s]}
                            </option>
                        ))}
                    </select>
                </label>
            </div>
            {data.loading ? (
                <Busy />
            ) : data.error ? (
                <Alert>{data.error}</Alert>
            ) : (
                <>
                    {data.data?.length ? (
                        <div className="table-scroll">
                            <table>
                                <thead>
                                    <tr>
                                        <th>Documento</th>
                                        <th>Estado</th>
                                        <th>Perfil e intento</th>
                                        <th>Consulta</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {data.data.map((row) => (
                                        <tr key={row.id}>
                                            <td>
                                                <strong>{row.code}</strong>
                                                <div className="muted">
                                                    {row.pages} páginas
                                                </div>
                                            </td>
                                            <td>
                                                <span
                                                    className={
                                                        "intake-status " +
                                                        row.state
                                                    }
                                                >
                                                    {processingStates[
                                                        row.state
                                                    ] ?? row.state}
                                                </span>
                                                {row.reason && (
                                                    <p className="metadata-row-note">
                                                        {cause(row.reason)}
                                                    </p>
                                                )}
                                            </td>
                                            <td>
                                                {row.profile_version
                                                    ? "Perfil v" +
                                                      row.profile_version
                                                    : "Perfil por asignar"}
                                                <div className="muted">
                                                    Intento {row.attempt}
                                                </div>
                                            </td>
                                            <td>
                                                <button
                                                    className="button subtle"
                                                    aria-label={
                                                        "Ver documento " +
                                                        row.code
                                                    }
                                                    onClick={() =>
                                                        setSelected(row.id)
                                                    }
                                                >
                                                    Ver detalle
                                                    <ArrowUpRight
                                                        size={16}
                                                        aria-hidden="true"
                                                    />
                                                </button>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    ) : (
                        <div className="metadata-empty">
                            <BookOpen size={36} aria-hidden="true" />
                            <h3>No hay documentos en esta consulta</h3>
                            <p>
                                Los PDF admitidos desde la carpeta del fondo
                                aparecerán aquí con su estado.
                            </p>
                        </div>
                    )}
                    <Pagination
                        offset={offset}
                        count={data.data?.length ?? 0}
                        onChange={setOffset}
                    />
                </>
            )}
            {selected && (
                <DocumentModal id={selected} close={() => setSelected("")} />
            )}
        </section>
    );
}
function FailureAction({
    row,
    action,
    close,
    done,
}: {
    row: ProcessingFailure;
    action: "retry" | "dismiss";
    close: () => void;
    done: () => void;
}) {
    const { api } = useAuth();
    const [busy, setBusy] = useState(false),
        [error, setError] = useState("");
    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        setBusy(true);
        setError("");
        const reason = String(
            new FormData(event.currentTarget).get("reason"),
        ).trim();
        try {
            await api.processing.failureAction(row.id, action, reason);
            done();
        } catch (e) {
            setError(errorMessage(e));
        } finally {
            setBusy(false);
        }
    }
    const title =
        action === "retry" ? "Reprocesar documento" : "Retirar de reintentos";
    return (
        <Modal title={title} busy={busy} onClose={close}>
            <p>
                <strong>{row.code ?? row.original_name}</strong>
            </p>
            <p>
                {action === "retry"
                    ? "Se registrará un nuevo intento con el perfil activo; el intento anterior se conserva."
                    : "El documento saldrá de la lista de reintentos. El PDF y el historial se conservan."}
            </p>
            {action === "retry" &&
                row.reason === "provider_outcome_unknown" && (
                    <p className="metadata-notes">
                        La llamada anterior pudo haberse facturado. Un nuevo
                        intento puede generar otro cargo.
                    </p>
                )}
            <form
                className="intake-form metadata-action-form"
                onSubmit={(e) => void submit(e)}
            >
                {error && <Alert>{error}</Alert>}
                <label htmlFor="failure-reason">Motivo de la acción</label>
                <textarea
                    id="failure-reason"
                    name="reason"
                    required
                    minLength={3}
                    maxLength={500}
                    rows={3}
                    disabled={busy}
                    placeholder="Explica qué se hará y por qué"
                />
                <div className="form-actions">
                    <button
                        type="button"
                        className="button"
                        disabled={busy}
                        onClick={close}
                    >
                        Cancelar
                    </button>
                    <button className="button primary" disabled={busy}>
                        {busy ? "Guardando…" : title}
                    </button>
                </div>
            </form>
        </Modal>
    );
}
function Failures({ fonds }: { fonds: string }) {
    const { api, user } = useAuth();
    const [offset, setOffset] = useState(0);
    const [action, setAction] = useState<{
        row: ProcessingFailure;
        command: "retry" | "dismiss";
    } | null>(null);
    const [notice, setNotice] = useState("");
    const data = useResource(
        useCallback(
            (signal) => api.processing.failures(fonds, offset, signal),
            [api, fonds, offset],
        ),
    );
    const can = (permission: string) =>
        user?.is_superuser || user?.permissions.includes(permission);
    return (
        <section className="panel metadata-panel">
            <div className="section-heading">
                <div>
                    <h2>Fallidos por atender</h2>
                    <p className="muted">
                        Cada acción conserva quién la realizó, cuándo y por qué.
                    </p>
                </div>
                <button
                    className="button"
                    onClick={data.refresh}
                    disabled={data.loading}
                >
                    <RefreshCw size={16} aria-hidden="true" />
                    Actualizar
                </button>
            </div>
            {notice && <Alert success>{notice}</Alert>}
            {data.loading ? (
                <Busy />
            ) : data.error ? (
                <Alert>{data.error}</Alert>
            ) : (
                <>
                    {data.data?.length ? (
                        <div className="table-scroll">
                            <table>
                                <thead>
                                    <tr>
                                        <th>Documento</th>
                                        <th>Motivo y etapa</th>
                                        <th>Acciones</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {data.data.map((row) => (
                                        <tr key={row.id}>
                                            <td>
                                                <strong>
                                                    {row.code ??
                                                        row.original_name}
                                                </strong>
                                                <div className="muted">
                                                    {date(row.created_at)}
                                                </div>
                                            </td>
                                            <td>
                                                <p className="metadata-row-note">
                                                    {cause(row.reason)}
                                                </p>
                                                <span className="muted">
                                                    {row.stage === "admission"
                                                        ? "Ingreso"
                                                        : "Procesamiento"}
                                                </span>
                                            </td>
                                            <td>
                                                <div className="metadata-row-actions">
                                                    {can("failed.retry") && (
                                                        <button
                                                            className="button"
                                                            disabled={
                                                                (row.stage ===
                                                                    "processing" &&
                                                                    ![
                                                                        "failed",
                                                                        "blocked",
                                                                    ].includes(
                                                                        row.execution_state ??
                                                                            "",
                                                                    )) ||
                                                                (row.stage ===
                                                                    "admission" &&
                                                                    !can(
                                                                        "processing.start",
                                                                    ))
                                                            }
                                                            title={
                                                                row.stage ===
                                                                "admission"
                                                                    ? "Requiere también permiso para iniciar ingreso"
                                                                    : undefined
                                                            }
                                                            onClick={() =>
                                                                setAction({
                                                                    row,
                                                                    command:
                                                                        "retry",
                                                                })
                                                            }
                                                        >
                                                            <RotateCcw
                                                                size={15}
                                                                aria-hidden="true"
                                                            />
                                                            Reprocesar
                                                        </button>
                                                    )}
                                                    {can("failed.dismiss") && (
                                                        <button
                                                            className="button subtle"
                                                            onClick={() =>
                                                                setAction({
                                                                    row,
                                                                    command:
                                                                        "dismiss",
                                                                })
                                                            }
                                                        >
                                                            <Trash2
                                                                size={15}
                                                                aria-hidden="true"
                                                            />
                                                            Retirar
                                                        </button>
                                                    )}
                                                    {!can("failed.retry") &&
                                                        !can(
                                                            "failed.dismiss",
                                                        ) && (
                                                            <span className="muted">
                                                                Solo consulta
                                                            </span>
                                                        )}
                                                </div>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    ) : (
                        <div className="metadata-empty">
                            <FileCheck2 size={36} aria-hidden="true" />
                            <h3>No hay fallidos pendientes</h3>
                            <p>
                                Las retiradas y los intentos anteriores se
                                conservan en el historial.
                            </p>
                        </div>
                    )}
                    <Pagination
                        offset={offset}
                        count={data.data?.length ?? 0}
                        onChange={setOffset}
                    />
                </>
            )}
            {action && (
                <FailureAction
                    row={action.row}
                    action={action.command}
                    close={() => setAction(null)}
                    done={() => {
                        setNotice(
                            action.command === "retry"
                                ? "El reintento quedó registrado."
                                : "Documento retirado de reintentos; PDF e historial conservados.",
                        );
                        setAction(null);
                        data.refresh();
                    }}
                />
            )}
        </section>
    );
}
function Profiles({ fonds }: { fonds: string }) {
    const { api } = useAuth();
    const [draft, setDraft] = useState<ProfileDefinition | null>(null);
    const [notice, setNotice] = useState("");
    const data = useResource(
        useCallback(
            async (signal) => {
                const [profiles, template] = await Promise.all([
                    api.processing.profiles(fonds, signal),
                    api.processing.template(signal),
                ]);
                return { profiles, template };
            },
            [api, fonds],
        ),
    );
    return (
        <section className="panel metadata-panel">
            <div className="section-heading">
                <div>
                    <h2>Perfiles de descripción</h2>
                    <p className="muted">
                        Campos e instrucciones por fondo. Cada cambio crea una
                        versión.
                    </p>
                </div>
                <button
                    className="button primary"
                    disabled={!data.data}
                    onClick={() =>
                        setDraft(
                            data.data?.profiles.find((p) => p.active)
                                ?.definition ??
                                data.data?.template ??
                                null,
                        )
                    }
                >
                    <Settings2 size={16} aria-hidden="true" />
                    Nueva versión
                </button>
            </div>
            {notice && <Alert success>{notice}</Alert>}
            {data.loading ? (
                <Busy />
            ) : data.error ? (
                <Alert>{data.error}</Alert>
            ) : (
                <>
                    {!data.data?.profiles.length ? (
                        <div className="metadata-empty">
                            <Settings2 size={36} aria-hidden="true" />
                            <h3>Prepara el primer perfil del fondo</h3>
                            <p>
                                Puedes comenzar con los campos propuestos y
                                adaptarlos a tu biblioteca.
                            </p>
                            <button
                                className="button"
                                onClick={() =>
                                    setDraft(data.data?.template ?? null)
                                }
                            >
                                Crear primer perfil
                            </button>
                        </div>
                    ) : (
                        <div className="table-scroll">
                            <table>
                                <thead>
                                    <tr>
                                        <th>Versión</th>
                                        <th>Nombre y campos</th>
                                        <th>Creada</th>
                                        <th>Configuración</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {data.data.profiles.map((profile) => (
                                        <tr key={profile.id}>
                                            <td>
                                                <strong>
                                                    v{profile.version}
                                                </strong>
                                                {profile.active && (
                                                    <span className="intake-status succeeded">
                                                        Activa
                                                    </span>
                                                )}
                                            </td>
                                            <td>
                                                {profile.definition.name}
                                                <div className="muted">
                                                    {
                                                        profile.definition
                                                            .fields.length
                                                    }{" "}
                                                    campos
                                                </div>
                                            </td>
                                            <td>{date(profile.created_at)}</td>
                                            <td>
                                                <button
                                                    className="button subtle"
                                                    onClick={() =>
                                                        setDraft(
                                                            profile.definition,
                                                        )
                                                    }
                                                >
                                                    Usar como borrador
                                                </button>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </>
            )}
            {draft && (
                <ProfileEditor
                    fonds={fonds}
                    initial={draft}
                    close={() => setDraft(null)}
                    done={() => {
                        setDraft(null);
                        setNotice(
                            "Nueva versión guardada y activa para próximos intentos.",
                        );
                        data.refresh();
                    }}
                />
            )}
        </section>
    );
}
function Workspace({ fonds }: { fonds: string }) {
    const { user } = useAuth();
    const can = (permission: string) =>
        !!user?.is_superuser || !!user?.permissions.includes(permission);
    const [view, setView] = useState(
        can("documents.read") ? "documents" : "failures",
    );
    const tabs = [
        {
            id: "documents",
            label: "Documentos",
            allowed: can("documents.read"),
        },
        { id: "failures", label: "Fallidos", allowed: can("failed.read") },
        { id: "profiles", label: "Perfiles", allowed: !!user?.is_superuser },
    ];
    return (
        <>
            <nav
                className="metadata-tabs"
                aria-label="Consultas de procesamiento"
            >
                {tabs
                    .filter((t) => t.allowed)
                    .map((tab) => (
                        <button
                            key={tab.id}
                            className={view === tab.id ? "active" : ""}
                            aria-pressed={view === tab.id}
                            onClick={() => setView(tab.id)}
                        >
                            {tab.label}
                        </button>
                    ))}
            </nav>
            {view === "documents" ? (
                <Documents fonds={fonds} />
            ) : view === "profiles" ? (
                <Profiles fonds={fonds} />
            ) : (
                <Failures fonds={fonds} />
            )}
        </>
    );
}
export function ProcessingPage() {
    const { api, user } = useAuth();
    const overview = useResource(
        useCallback((signal) => api.processing.overview(signal), [api]),
    );
    const [selected, setSelected] = useState("");
    const fonds = selected || overview.data?.fonds[0]?.id || "";
    return (
        <>
            <PageHeading
                eyebrow="DESCRIPCIÓN DOCUMENTAL"
                title="Documentos y metadatos"
                description="Consulta el resultado, comprende los fallos y conserva la historia de cada documento."
                action={
                    <a className="button" href="#ingreso">
                        <FolderInput size={17} aria-hidden="true" />
                        Ir a ingreso
                    </a>
                }
            />
            {overview.loading ? (
                <Busy />
            ) : overview.error ? (
                <Alert>{overview.error}</Alert>
            ) : (
                <>
                    <section className="metadata-context panel">
                        <label>
                            Fondo documental
                            <select
                                value={fonds}
                                onChange={(e) => setSelected(e.target.value)}
                            >
                                {overview.data?.fonds.map((f) => (
                                    <option value={f.id} key={f.id}>
                                        {f.name}
                                    </option>
                                ))}
                            </select>
                        </label>
                        <div className="metadata-engine">
                            <span className="eyebrow">
                                MOTOR DE DESCRIPCIÓN
                            </span>
                            <strong>OpenAI</strong>
                            <span className="muted">
                                {overview.data?.model}
                            </span>
                            {user?.is_superuser && (
                                <span className="metadata-key-state">
                                    {overview.data?.payment_approval_required
                                        ? "Consumo real sujeto a autorización por prueba"
                                        : overview.data?.key_configured
                                          ? "Clave configurada en el servidor"
                                          : "Clave pendiente de configuración"}
                                </span>
                            )}
                        </div>
                    </section>
                    {overview.data?.payment_approval_required && (
                        <div className="metadata-stage-note">
                            <BookOpen size={21} aria-hidden="true" />
                            <div>
                                <strong>Piloto aislado</strong>
                                <p>
                                    El consumo de IA requiere confirmar cada
                                    prueba. Añadir una clave con saldo no inicia
                                    envíos automáticamente.
                                </p>
                            </div>
                        </div>
                    )}
                    {overview.data?.worker_deferred && (
                        <div className="metadata-stage-note">
                            <BookOpen size={21} aria-hidden="true" />
                            <div>
                                <strong>
                                    Preparación y consulta disponibles
                                </strong>
                                <p>
                                    El procesamiento automático está pendiente
                                    de habilitación. Puedes preparar perfiles,
                                    ingresar documentos y consultar su
                                    historial.
                                </p>
                            </div>
                        </div>
                    )}
                    {fonds ? (
                        <Workspace key={fonds} fonds={fonds} />
                    ) : (
                        <p className="empty-state">
                            No tienes fondos disponibles. Solicita al
                            superusuario el acceso correspondiente.
                        </p>
                    )}
                </>
            )}
        </>
    );
}
