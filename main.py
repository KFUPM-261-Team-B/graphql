import os

import httpx
import strawberry
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from graphql import GraphQLError
from strawberry.fastapi import GraphQLRouter

S3_URL = os.environ["S3_URL"].rstrip("/")


@strawberry.type
class HistoryItem:
    id: str
    title: str
    prompt: str
    text: str
    created_at: str


S1_URL = os.environ["S1_URL"].rstrip("/")


@strawberry.type
class Weather:
    location: str
    lat: float
    lon: float
    temp_c: float
    condition: str
    description: str
    icon_url: str


@strawberry.type
class Query:
    @strawberry.field
    async def weather(
        self,
        lat: float | None = None,
        lon: float | None = None,
        city: str | None = None,
    ) -> Weather:
        if city and city.strip():
            params = {"city": city.strip()}
        elif lat is not None and lon is not None:
            params = {"lat": lat, "lon": lon}
        else:
            raise GraphQLError("Provide a city or both lat and lon.")

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.get(
                    f"{S1_URL}/weather", params=params
                )
        except httpx.RequestError as error:
            raise GraphQLError("Could not reach the weather service.") from error

        if response.status_code != 200:
            try:
                message = response.json().get("error")
            except ValueError:
                message = None
            raise GraphQLError(message or "The weather service request failed.")

        try:
            item = response.json()
            return Weather(
                location=item["location"],
                lat=float(item["lat"]),
                lon=float(item["lon"]),
                temp_c=float(item["temp_c"]),
                condition=item["condition"],
                description=item["description"],
                icon_url=item["icon_url"],
            )
        except (ValueError, KeyError, TypeError) as error:
            raise GraphQLError("The weather service returned an invalid response.") from error

    @strawberry.field
    async def history(self) -> list[HistoryItem]:
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.get(f"{S3_URL}/history")
        except httpx.RequestError as error:
            raise GraphQLError("Could not reach the history service.") from error

        if response.status_code != 200:
            raise GraphQLError("The history service could not list results.")

        try:
            return [
                HistoryItem(
                    id=item["id"],
                    title=item.get("title") or "",
                    prompt=item["prompt"],
                    text=item.get("text") or "",
                    created_at=item["created_at"],
                )
                for item in response.json()
            ]
        except (ValueError, KeyError, TypeError) as error:
            raise GraphQLError("The history service returned an invalid response.") from error


    @strawberry.field
    async def history_item(self, id: str) -> HistoryItem:
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.get(
                    f"{S3_URL}/history/{id}",
                )
        except httpx.RequestError as error:
            raise GraphQLError("Could not reach the history service.") from error

        if response.status_code == 404:
            raise GraphQLError("History item not found.")
        if response.status_code != 200:
            raise GraphQLError("The history service could not retrieve the item.")

        try:
            item = response.json()
            return HistoryItem(
                id=item["id"],
                title=item.get("title") or "",
                prompt=item["prompt"],
                text=item.get("text") or "",
                created_at=item["created_at"],
            )
        except (ValueError, KeyError, TypeError) as error:
            raise GraphQLError("The history service returned an invalid response.") from error



@strawberry.type
class SaveResultResponse:
    id: str
    created_at: str


S2_URL = os.environ["S2_URL"].rstrip("/")


@strawberry.type
class GeneratedResult:
    prompt: str
    image_base64: str
    image_mime: str
    text: str | None = None


@strawberry.type
class Mutation:
    @strawberry.mutation
    async def generate(self, prompt: str) -> GeneratedResult:
        if not prompt.strip():
            raise GraphQLError("Prompt must not be empty.")

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{S2_URL}/generate", json={"prompt": prompt}
                )
        except httpx.RequestError as error:
            raise GraphQLError("Could not reach the image generation service.") from error

        if response.status_code != 200:
            try:
                message = response.json().get("error")
            except ValueError:
                message = None
            raise GraphQLError(message or "Image generation failed.")

        try:
            item = response.json()
            if not item["image_base64"]:
                raise ValueError("Image is empty.")
            return GeneratedResult(
                prompt=item["prompt"],
                image_base64=item["image_base64"],
                image_mime=item["image_mime"],
                text=item.get("text"),
            )
        except (ValueError, KeyError, TypeError) as error:
            raise GraphQLError("The generation service returned an invalid response.") from error

    @strawberry.mutation
    async def save_result(
        self,
        prompt: str,
        image_base64: str,
        image_mime: str,
        title: str | None = None,
        text: str | None = None,
    ) -> SaveResultResponse:
        payload = {
            "prompt": prompt,
            "image_base64": image_base64,
            "image_mime": image_mime,
            "title": title,
            "text": text,
        }

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{S3_URL}/history", json=payload
                )
        except httpx.RequestError as error:
            raise GraphQLError("Could not reach the history service.") from error

        if response.status_code != 201:
            try:
                message = response.json().get("error")
            except ValueError:
                message = None
            raise GraphQLError(message or "The history service could not save the result.")

        try:
            result = response.json()
            return SaveResultResponse(
                id=result["id"],
                created_at=result["created_at"],
            )
        except (ValueError, KeyError, TypeError) as error:
            raise GraphQLError("The history service returned an invalid response.") from error


    @strawberry.mutation
    async def rename_result(self, id: str, title: str) -> HistoryItem:
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.patch(
                    f"{S3_URL}/history/{id}",
                    json={"title": title},
                )
        except httpx.RequestError as error:
            raise GraphQLError("Could not reach the history service.") from error

        if response.status_code != 200:
            try:
                message = response.json().get("error")
            except ValueError:
                message = None
            raise GraphQLError(message or "The history service could not rename the item.")

        try:
            item = response.json()
            return HistoryItem(
                id=item["id"],
                title=item.get("title") or "",
                prompt=item["prompt"],
                text=item.get("text") or "",
                created_at=item["created_at"],
            )
        except (ValueError, KeyError, TypeError) as error:
            raise GraphQLError("The history service returned an invalid response.") from error


    @strawberry.mutation
    async def delete_result(self, id: str) -> bool:
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.delete(f"{S3_URL}/history/{id}")
        except httpx.RequestError as error:
            raise GraphQLError("Could not reach the history service.") from error

        if response.status_code != 204:
            try:
                message = response.json().get("error")
            except ValueError:
                message = None
            raise GraphQLError(message or "The history service could not delete the item.")

        return True


schema = strawberry.Schema(query=Query, mutation=Mutation)

app = FastAPI(title="Team GraphQL Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["POST"],
    allow_headers=["Content-Type"],
)

app.include_router(
    GraphQLRouter(schema, allow_queries_via_get=False),
    prefix="/graphql",
)


@app.get("/health")
def health():
    return {"status": "ok"}
