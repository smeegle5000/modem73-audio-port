#pragma once
// modem73-audio-port: the few things modem73's own files need to know
// about the harness. Included from kiss_tnc.hh. Everything is empty or
// null by default, so modem73 behaves as stock until the harness fills it.

#include <cstdint>
#include <functional>
#include <memory>
#include <vector>

namespace fork_audio {

class Harness;

// Carried on every TxPacket (TxPacket::fork).
struct TxTag {
    uint64_t job = 0;  // 0 = not tracked (beacons, or no audio port)
    std::shared_ptr<const std::vector<float>> raw;  // audio clip: played instead of encoding data
    bool answer = false;  // fast "responder" channel access
};

// Called from modem73's TX thread. quiet/contention are the CSMA gate's
// draws for this packet.
struct TxHooks {
    std::function<void(const TxTag&, int quiet_ms, int contention_ms, bool responder)> waiting;
    std::function<void(const TxTag&)> begin;             // about to transmit this packet
    std::function<void(const TxTag&, bool sent)> end;    // transmit() returned
};

}  // namespace fork_audio
