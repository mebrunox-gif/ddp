import hashlib
import json
import os
import time
from pathlib import Path
import urllib.request

ENDPOINT = "https://open-api.affiliate.shopee.com.br/graphql"
SAIDA_JSON = Path("ofertas_pet.json")

TERMOS_PET = [
    "coleira pet",
    "comedouro automatico pet",
    "cama cachorro gato",
    "brinquedo pet",
]


def assinar_requisicao(app_id: str, secret: str, payload_str: str, timestamp: int) -> str:
    base = f"{app_id}{timestamp}{payload_str}{secret}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def consultar_shopee(app_id: str, secret: str, keyword: str, limit: int = 6) -> list[dict]:
    timestamp = int(time.time())
    query = """
    query ProductOfferV2($keyword: String!, $page: Int, $limit: Int) {
      productOfferV2(keyword: $keyword, page: $page, limit: $limit) {
        nodes {
          itemId
          productName
          priceMin
          priceMax
          imageUrl
          offerLink
          productLink
        }
      }
    }
    """
    payload = {
        "query": query,
        "variables": {
            "keyword": keyword,
            "page": 1,
            "limit": limit,
        },
    }
    payload_str = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    assinatura = assinar_requisicao(app_id, secret, payload_str, timestamp)

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"SHA256 Credential={app_id}, Timestamp={timestamp}, Signature={assinatura}",
    }

    req = urllib.request.Request(
        ENDPOINT,
        data=payload_str.encode("utf-8"),
        headers=headers,
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=25) as resp:
        raw = resp.read().decode("utf-8")
        data = json.loads(raw)

    if "errors" in data and data["errors"]:
        raise RuntimeError(f"Erro GraphQL Shopee ({keyword}): {data['errors']}")

    nodes = (
        data.get("data", {})
        .get("productOfferV2", {})
        .get("nodes", [])
    )
    return nodes or []


def normalizar_item(node: dict, termo: str) -> dict | None:
    link = node.get("offerLink") or node.get("productLink") or ""
    imagem = node.get("imageUrl") or ""
    titulo = (node.get("productName") or "").strip()

    if not link or not imagem or not titulo:
        return None

    preco_raw = node.get("priceMin")
    preco = None
    if preco_raw is not None and str(preco_raw).strip() != "":
        try:
            valor = float(preco_raw)
            if valor > 0:
                preco = round(valor, 2)
        except ValueError:
            preco = None

    item_id = str(node.get("itemId") or abs(hash(link)))
    return {
        "id": f"shopee_{item_id}",
        "tipo": "Shopee · Pet",
        "termo": termo,
        "titulo": titulo[:90],
        "descricao": f"Oferta selecionada na Shopee para {termo}.",
        "imagem": imagem,
        "link": link,
        "cta": "Ver na Shopee",
        "preco": preco,
        "precoAnterior": None,
    }


def main() -> None:
    app_id = os.environ.get("SHOPEE_APP_ID", "").strip()
    secret = os.environ.get("SHOPEE_APP_SECRET", "").strip()

    if not app_id or not secret:
        raise RuntimeError("Defina SHOPEE_APP_ID e SHOPEE_APP_SECRET nos Secrets do GitHub.")

    ofertas_por_id: dict[str, dict] = {}

    for termo in TERMOS_PET:
        try:
            nodes = consultar_shopee(app_id, secret, termo, limit=6)
            for node in nodes:
                item = normalizar_item(node, termo)
                if item and item["id"] not in ofertas_por_id:
                    ofertas_por_id[item["id"]] = item
        except Exception as exc:
            print(f"[AVISO] Falha ao buscar '{termo}': {exc}")

    resultado = list(ofertas_por_id.values())
    SAIDA_JSON.write_text(
        json.dumps(resultado, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Salvos {len(resultado)} itens em {SAIDA_JSON}")


if __name__ == "__main__":
    main()
