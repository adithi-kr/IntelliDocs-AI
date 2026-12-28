import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import DashboardLayout from "../layouts/DashboardLayout";
import DocumentCard from "../components/DocumentCard";
import api, { errorMessage } from "../api/api";
import "../styles/Dashboard.css";

const PAGE_SIZE = 24;
const EMPTY = { items: [], total: 0, subjects: [] };

/** Pages whose text matches the search. */
function PassageResults({ results }) {
    if (!results.length) return null;

    return (
        <section>
            <h2>Inside your PDFs</h2>
            <ul className="passage-results">
                {results.map((r, i) => (
                    <li key={i}>
                        <Link to={`/documents/${r.document_id}`}>
                            <strong>{r.filename.replace(/\.pdf$/i, "")}</strong>
                            {r.page && <> · page {r.page}</>}
                            <p>{r.snippet.map((s, j) => (s.match ? <mark key={j}>{s.text}</mark> : s.text))}</p>
                        </Link>
                    </li>
                ))}
            </ul>
        </section>
    );
}

function Documents() {
    const [library, setLibrary] = useState(EMPTY);
    const [passages, setPassages] = useState([]);
    const [loading, setLoading] = useState(true);
    const [loadingMore, setLoadingMore] = useState(false);
    const [error, setError] = useState("");
    const [subject, setSubject] = useState("");
    const [searchParams] = useSearchParams();
    const query = (searchParams.get("q") || "").trim();

    useEffect(() => {
        // Wait until typing pauses, and ignore answers to older searches
        const request = new AbortController();
        const timer = setTimeout(async () => {
            const options = { signal: request.signal };
            try {
                const [docs, found] = await Promise.all([
                    api.get("/documents", { ...options, params: { q: query, subject, limit: PAGE_SIZE } }),
                    query.length > 1 ? api.get("/search", { ...options, params: { q: query } }) : { data: [] },
                ]);
                setLibrary(docs.data);
                setPassages(found.data);
                setError("");
            } catch (err) {
                if (request.signal.aborted) return;
                setError(errorMessage(err, "Couldn't load your library."));
            }
            setLoading(false);
        }, query ? 250 : 0);

        return () => {
            clearTimeout(timer);
            request.abort();
        };
    }, [query, subject]);

    const loadMore = async () => {
        setLoadingMore(true);
        try {
            const res = await api.get("/documents", {
                params: { q: query, subject, limit: PAGE_SIZE, offset: library.items.length },
            });
            setLibrary((l) => ({ ...res.data, items: [...l.items, ...res.data.items] }));
        } catch (err) {
            setError(errorMessage(err, "Couldn't load more documents."));
        } finally {
            setLoadingMore(false);
        }
    };

    const handleDelete = async (doc) => {
        if (!window.confirm(`Delete "${doc.filename}"? This can't be undone.`)) return;

        try {
            await api.delete(`/documents/${doc.id}`);
            setLibrary((l) => ({ ...l, items: l.items.filter((d) => d.id !== doc.id), total: l.total - 1 }));
            setPassages((list) => list.filter((p) => p.document_id !== doc.id));
        } catch (err) {
            setError(errorMessage(err, "Couldn't delete that document."));
        }
    };

    const { items, total, subjects } = library;

    return (
        <DashboardLayout>
            <div className="page-head">
                <div>
                    <span className="hand page-hand">your bookshelf</span>
                    <h1>My Library</h1>
                    <p>
                        {total} document{total === 1 ? "" : "s"}
                        {query && <> with “{query}” in the name, subject or tags</>}
                    </p>
                </div>
                <Link to="/upload" className="btn-ink">
                    <i className="bi bi-plus-lg"></i> Add document
                </Link>
            </div>

            {error && (
                <div className="notice notice-error mb-4" role="alert">
                    <i className="bi bi-exclamation-circle"></i> {error}
                </div>
            )}

            {subjects.length > 1 && (
                <div className="filter-chips" role="group" aria-label="Filter by subject">
                    {["", ...subjects].map((s) => (
                        <button
                            key={s}
                            aria-pressed={subject === s}
                            className={`chip ${subject === s ? "active" : ""}`}
                            onClick={() => setSubject(s)}
                        >
                            {s || "All"}
                        </button>
                    ))}
                </div>
            )}

            {loading ? (
                <div className="doc-grid">
                    {[1, 2, 3, 4, 5, 6].map((n) => <div key={n} className="doc-card skeleton" />)}
                </div>
            ) : (
                <>
                    <PassageResults results={passages} />

                    {items.length > 0 ? (
                        <div className="doc-grid">
                            {items.map((doc) => (
                                <DocumentCard key={doc.id} doc={doc} onDelete={handleDelete} />
                            ))}
                        </div>
                    ) : !query && !subject && !error ? (
                        <div className="empty-state">
                            <i className="bi bi-bookshelf"></i>
                            <h3>No documents yet</h3>
                            <p>Upload lecture notes or a textbook chapter to start building your library.</p>
                            <Link to="/upload" className="btn-ink">Upload a PDF</Link>
                        </div>
                    ) : passages.length === 0 && !error && (
                        <div className="empty-state">
                            <i className="bi bi-search"></i>
                            <h3>Nothing matches</h3>
                            <p>Try a different word, or clear the subject filter.</p>
                        </div>
                    )}

                    {items.length < total && (
                        <button className="btn-paper mt-4" onClick={loadMore} disabled={loadingMore}>
                            {loadingMore ? "Loading…" : `Show more (${total - items.length} left)`}
                        </button>
                    )}
                </>
            )}
        </DashboardLayout>
    );
}

export default Documents;
