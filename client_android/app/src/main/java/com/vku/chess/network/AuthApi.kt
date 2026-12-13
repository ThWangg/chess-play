package com.vku.chess.network

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

data class UserProfile(
    val username: String,
    val elo: Int,
    val wins: Int,
    val losses: Int,
    val draws: Int
)

data class GameRecord(
    val whitePlayer: String,
    val blackPlayer: String,
    val winner: String,
    val termination: String,
    val mode: String,
    val createdAt: String
)

object AuthApi {
    private suspend fun postJson(urlStr: String, body: JSONObject): Pair<JSONObject?, String> =
        withContext(Dispatchers.IO) {
            try {
                val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    connectTimeout = 5000
                    readTimeout = 5000
                    doOutput = true
                    setRequestProperty("Content-Type", "application/json")
                    setRequestProperty("ngrok-skip-browser-warning", "true")
                }
                conn.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
                val code = conn.responseCode
                val stream = if (code in 200..299) conn.inputStream else conn.errorStream
                val text = stream?.bufferedReader()?.readText() ?: ""
                val json = if (text.isNotEmpty()) JSONObject(text) else JSONObject()
                if (code in 200..299) json to ""
                else null to json.optString("detail", "Lỗi HTTP $code")
            } catch (e: Exception) {
                null to "Không thể kết nối server: ${e.message}"
            }
        }

    private suspend fun getJson(urlStr: String): Pair<JSONObject?, String> =
        withContext(Dispatchers.IO) {
            try {
                val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
                    requestMethod = "GET"
                    connectTimeout = 5000
                    readTimeout = 5000
                    setRequestProperty("ngrok-skip-browser-warning", "true")
                }
                val code = conn.responseCode
                val stream = if (code in 200..299) conn.inputStream else conn.errorStream
                val text = stream?.bufferedReader()?.readText() ?: ""
                val json = if (text.isNotEmpty()) JSONObject(text) else JSONObject()
                if (code in 200..299) json to ""
                else null to json.optString("detail", "Lỗi HTTP $code")
            } catch (e: Exception) {
                null to "Không thể kết nối server: ${e.message}"
            }
        }

    private fun parseUser(u: JSONObject): UserProfile = UserProfile(
        username = u.optString("username"),
        elo = u.optInt("elo", 1200),
        wins = u.optInt("wins", 0),
        losses = u.optInt("losses", 0),
        draws = u.optInt("draws", 0)
    )

    suspend fun register(serverUrl: String, username: String, password: String): Pair<UserProfile?, String> {
        val base = serverUrl.trim().trimEnd('/')
        val (res, err) = postJson(
            "$base/api/register",
            JSONObject().put("username", username).put("password", password)
        )
        val u = res?.optJSONObject("user") ?: return null to err
        return parseUser(u) to ""
    }

    suspend fun login(serverUrl: String, username: String, password: String): Pair<UserProfile?, String> {
        val base = serverUrl.trim().trimEnd('/')
        val (res, err) = postJson(
            "$base/api/login",
            JSONObject().put("username", username).put("password", password)
        )
        val u = res?.optJSONObject("user") ?: return null to err
        return parseUser(u) to ""
    }

    suspend fun fetchProfile(serverUrl: String, username: String): Triple<UserProfile?, List<GameRecord>, String> {
        val base = serverUrl.trim().trimEnd('/')
        val (res, err) = getJson("$base/api/profile/$username")
        if (res == null) return Triple(null, emptyList(), err)
        val u = res.optJSONObject("user")?.let(::parseUser)
        val arr = res.optJSONArray("games")
        val list = mutableListOf<GameRecord>()
        if (arr != null) {
            for (i in 0 until arr.length()) {
                val g = arr.getJSONObject(i)
                list.add(
                    GameRecord(
                        whitePlayer = g.optString("white_player"),
                        blackPlayer = g.optString("black_player"),
                        winner = g.optString("winner"),
                        termination = g.optString("termination"),
                        mode = g.optString("mode"),
                        createdAt = g.optString("created_at")
                    )
                )
            }
        }
        return Triple(u, list, "")
    }

    suspend fun saveGame(
        serverUrl: String,
        whitePlayer: String,
        blackPlayer: String,
        winner: String,
        termination: String,
        mode: String,
        pgn: String
    ) {
        val base = serverUrl.trim().trimEnd('/')
        if (base.isEmpty()) return
        postJson(
            "$base/api/games",
            JSONObject()
                .put("white_player", whitePlayer)
                .put("black_player", blackPlayer)
                .put("winner", winner)
                .put("termination", termination)
                .put("mode", mode)
                .put("pgn", pgn)
        )
    }
}
