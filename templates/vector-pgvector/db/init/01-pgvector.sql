-- Template vector-pgvector — schéma minimal pour le port VectorStore.
--
-- La dimension 256 correspond à l'embedder local par défaut du cœur
-- (`HashingEmbedder`). Si un autre fournisseur d'embeddings est branché,
-- ajuster la dimension ici ET recréer la table.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS chunk_embeddings (
    chunk_id        TEXT PRIMARY KEY,
    organization_id TEXT,
    embedding       vector(256) NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Index de voisinage (IVFFlat, cosinus) : utile au-delà de quelques
-- dizaines de milliers de fragments ; la recherche exhaustive reste
-- correcte en dessous.
CREATE INDEX IF NOT EXISTS chunk_embeddings_org_idx
    ON chunk_embeddings (organization_id);
