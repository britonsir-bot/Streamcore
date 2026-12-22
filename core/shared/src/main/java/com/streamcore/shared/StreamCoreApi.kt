package com.streamcore.shared

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

enum class StreamCoreRole { PLAYER, ADMIN }

class StreamCoreHttpException(val statusCode: Int, message: String) :
    IllegalStateException("StreamCore HTTP $statusCode: $message")

/** Shared client for the documented /api contract. Invoke from a coroutine. */
class StreamCoreApi(baseUrl: String, private val connectTimeoutMs: Int = 8000) {
    private val base = baseUrl.trim().trimEnd('/')

    suspend fun bootstrap(token: String, username: String, password: String,
                          deviceId: String, deviceName: String) =
        request("POST", "/api/auth/bootstrap", JSONObject()
            .put("username", username).put("password", password)
            .put("device_id", deviceId).put("device_name", deviceName),
            headers = mapOf("X-StreamCore-Bootstrap-Token" to token))

    suspend fun redeemPairing(code: String, username: String, password: String,
                              deviceId: String, deviceName: String, platform: String = "android") =
        request("POST", "/api/auth/pair", JSONObject()
            .put("code", code).put("username", username).put("password", password)
            .put("device_id", deviceId).put("device_name", deviceName).put("platform", platform))

    suspend fun login(username: String, password: String, deviceId: String) =
        request("POST", "/api/auth/login", JSONObject()
            .put("username", username).put("password", password).put("device_id", deviceId))

    suspend fun refresh(refreshToken: String) =
        request("POST", "/api/auth/refresh", JSONObject().put("refresh_token", refreshToken))

    suspend fun logout(accessToken: String, refreshToken: String) {
        request("POST", "/api/auth/logout", JSONObject().put("refresh_token", refreshToken), accessToken)
    }

    suspend fun get(path: String, accessToken: String) = request("GET", path, null, accessToken)
    suspend fun post(path: String, body: JSONObject, accessToken: String) =
        request("POST", path, body, accessToken)

    suspend fun playerSearch(query: String, source: String, accessToken: String): JSONObject {
        val q = java.net.URLEncoder.encode(query, "UTF-8")
        val s = java.net.URLEncoder.encode(source, "UTF-8")
        return get("/api/search?q=$q&source=$s", accessToken)
    }

    suspend fun adminDevices(accessToken: String) = get("/api/auth/devices", accessToken)
    suspend fun adminAudit(accessToken: String, limit: Int = 100) =
        get("/api/auth/audit?limit=$limit&offset=0", accessToken)

    suspend fun createPairing(role: StreamCoreRole, expiryMinutes: Int, accessToken: String): JSONObject {
        require(expiryMinutes in 1..60)
        return post("/api/auth/pairings", JSONObject()
            .put("role", if (role == StreamCoreRole.ADMIN) "admin" else "player")
            .put("expires_in_minutes", expiryMinutes), accessToken)
    }

    private suspend fun request(method: String, path: String, body: JSONObject?,
                                bearer: String? = null,
                                headers: Map<String, String> = emptyMap()): JSONObject =
        withContext(Dispatchers.IO) {
            require(path.startsWith("/api/")) { "Only StreamCore API paths are allowed" }
            val c = (URL(base + path).openConnection() as HttpURLConnection).apply {
                requestMethod = method
                connectTimeout = connectTimeoutMs
                readTimeout = 20000
                setRequestProperty("Accept", "application/json")
                bearer?.let { setRequestProperty("Authorization", "Bearer $it") }
                headers.forEach { (k, v) -> setRequestProperty(k, v) }
                if (body != null) {
                    doOutput = true
                    setRequestProperty("Content-Type", "application/json; charset=utf-8")
                }
            }
            try {
                if (body != null) c.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
                val status = c.responseCode
                val stream = if (status in 200..299) c.inputStream else c.errorStream
                val payload = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
                if (status !in 200..299) throw StreamCoreHttpException(status, payload)
                JSONObject(payload)
            } finally { c.disconnect() }
        }
}
