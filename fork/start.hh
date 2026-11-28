#pragma once
// modem73-audio-port: connects the audio port to a running KISSTNC and
// handles the JSON commands. main() calls fork_audio::start(tnc, config).

#include <memory>
#include <string>

#include "audio_port.hh"

static_assert(__BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__,
              "the audio port sends float32 as-is and needs a little-endian host");

namespace fork_audio {

inline const char* FEATURES[] = {"rx_audio", "subscribe"};

class Harness {
public:
    Harness(KISSTNC& tnc, const TNCConfig& config)
        : tnc_(tnc), port_(g_opts, config.sample_rate) {}

    ~Harness() {
        tnc_.rx_tap = nullptr;  // modem73's threads have stopped by now
        port_.stop();
    }

    bool start() {
        port_.on_message = [this](AudioPort& p, InMsg& m) { handle(p, m); };
        if (!port_.start()) return false;
        tnc_.rx_tap = [this](const float* samples, int n) {
            uint8_t flags = 0;
            if (tnc_.is_transmitting()) flags |= RX_TX_BLANKING;
            if (tnc_.channel_occupancy() > 50) flags |= RX_CHANNEL_BUSY;
            port_.push_rx_audio(samples, n, flags);
        };
        return true;
    }

private:
    void handle(AudioPort& p, InMsg& m) {
        if (m.type != T_MSG) return;  // other types arrive in later features; unknown ones are skipped
        cJSON* cmd = cJSON_ParseWithLength(m.payload.data(), m.payload.size());
        cJSON* reply = cJSON_CreateObject();
        if (!cmd || !cJSON_IsObject(cmd)) {
            error(reply, "error", "bad json");
        } else {
            cJSON* id = cJSON_GetObjectItemCaseSensitive(cmd, "id");
            const char* name = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(cmd, "cmd"));
            command(m.conn, name ? name : "", cmd, reply);
            if (id) cJSON_AddItemToObject(reply, "id", cJSON_Duplicate(id, true));
        }
        p.send_to(m.conn, reply);
        cJSON_Delete(reply);
        cJSON_Delete(cmd);
    }

    static void error(cJSON* reply, const std::string& what, const char* why) {
        cJSON_AddStringToObject(reply, "reply", what.c_str());
        cJSON_AddBoolToObject(reply, "ok", false);
        cJSON_AddStringToObject(reply, "error", why);
    }

    void command(uint64_t conn, const std::string& name, cJSON* cmd, cJSON* reply) {
        if (name == "hello") {
            cJSON_AddStringToObject(reply, "reply", "hello");
            cJSON_AddBoolToObject(reply, "ok", true);
            cJSON_AddNumberToObject(reply, "fork_version", FORK_VERSION);
            cJSON_AddNumberToObject(reply, "sample_rate", port_.sample_rate());
            cJSON_AddNumberToObject(reply, "sample_index", (double)port_.sample_index());
            cJSON* f = cJSON_AddArrayToObject(reply, "features");
            for (const char* s : FEATURES) cJSON_AddItemToArray(f, cJSON_CreateString(s));
        } else if (name == "subscribe") {
            cJSON* ra = cJSON_GetObjectItemCaseSensitive(cmd, "rx_audio");
            if (ra && !cJSON_IsBool(ra)) return error(reply, name, "rx_audio must be true or false");
            if (ra) port_.set_rx_audio(conn, cJSON_IsTrue(ra));
            cJSON_AddStringToObject(reply, "reply", "subscribe");
            cJSON_AddBoolToObject(reply, "ok", true);
        } else {
            error(reply, "error", name.empty() ? "no cmd" : "unknown command");
        }
    }

    KISSTNC& tnc_;
    AudioPort port_;
};

// Starts the audio port unless --audio-port 0. If it can't start, modem73
// runs on without it (the reason is logged).
inline std::unique_ptr<Harness> start(KISSTNC& tnc, const TNCConfig& config) {
    if (g_opts.port <= 0) return nullptr;
    auto h = std::make_unique<Harness>(tnc, config);
    if (!h->start()) return nullptr;
    return h;
}

}  // namespace fork_audio
