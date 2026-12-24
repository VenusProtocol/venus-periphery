import "../helpers/Rounding.spec";

/*
 * HubNavDeviationSentinel arithmetic: the drift added to the band, and the two trip points. The band and the reported
 * value are any value. The rules start from a nonzero reading on an open band, because a zero of either is judged without
 * a trip point.
 */

methods {
    function _.yieldGroupConfig(address) external => NONDET;
    function _.resourceConfig(address) external => NONDET;
    function _.navGuardStatus(address) external => NONDET;
    function _.navGuard(address resource) external
        => bandRead(calledContract, resource) expect IYieldGroupNav.NavBand;
}

/// Stored band per yield group and resource
persistent ghost mapping(address => mapping(address => uint128)) bandAnchorG;
persistent ghost mapping(address => mapping(address => uint128)) bandCentreG;
persistent ghost mapping(address => mapping(address => uint64)) bandDriftFromG;
persistent ghost mapping(address => mapping(address => uint16)) bandDriftBpsG;

function bandRead(address group, address resource) returns IYieldGroupNav.NavBand {
    IYieldGroupNav.NavBand band;
    // The fields the arithmetic reads come from the stored band; the others are free
    require band.anchor == bandAnchorG[group][resource] && band.centre == bandCentreG[group][resource]
        && band.driftFrom == bandDriftFromG[group][resource] && band.driftBps == bandDriftBpsG[group][resource];
    return band;
}

/// Basis points times the seconds in a year, the divisor of the drift (HubNavDeviationSentinel.sol:438)
definition driftScale() returns mathint = 10000 * 365 * 86400;

/// Drift rate times the time since the band was last saved
definition driftSoFar(env e, address group, address resource) returns mathint =
    bandDriftBpsG[group][resource] * (e.block.timestamp - bandDriftFromG[group][resource]);

definition upBps(address group, address resource) returns mathint =
    currentContract.navGuardConfigs[group][resource].pauseUpBps;
definition downBps(address group, address resource) returns mathint =
    currentContract.navGuardConfigs[group][resource].pauseDownBps;
definition minGap(address group, address resource) returns mathint =
    currentContract.navGuardConfigs[group][resource].minPauseGap;

/// The anchor grown by its drift, rounded down by less than 1 wei, which sizes both trip points
/// (HubNavDeviationSentinel.sol:393)
function grownAnchor(env e, address group, address resource) returns mathint {
    mathint growth;
    // The only number that fits: the drift of the stored anchor, rounded down
    require isFloor(growth, bandAnchorG[group][resource] * driftSoFar(e, group, resource), driftScale());
    return bandAnchorG[group][resource] + growth;
}

/// The centre grows by its yearly drift for the time passed, rounded down by less than 1 wei
/// (HubNavDeviationSentinel.sol:392, :438)
rule centreDriftRoundsDown(env e, address group, address resource) {
    uint256 centre;
    _, _, _, centre, _, _ = checkNavGuardDeviation(e, group, resource);
    // Scenario under test: the band was read and is open
    require centre != 0;
    mathint start = bandCentreG[group][resource];
    assert isFloor(centre - start, start * driftSoFar(e, group, resource), driftScale());
}

rule centreDriftRoundsDownSatisfy(env e, address group, address resource) {
    uint256 centre;
    _, _, _, centre, _, _ = checkNavGuardDeviation(e, group, resource);
    mathint start = bandCentreG[group][resource];
    satisfy start != 0 && centre > start
        && (centre - start) * driftScale() < start * driftSoFar(e, group, resource);
}

/// A value above the centre trips exactly when the gap is over the up threshold's share of the grown anchor and over the
/// minimum gap, whenever the check returns. Rounding the trip point down trips nothing early
/// (HubNavDeviationSentinel.sol:416)
rule upTripIsExact(env e, address group, address resource) {
    HubNavDeviationSentinel.NavGuardCheckStatus status;
    uint256 observed;
    uint256 centre;
    mathint anchor = grownAnchor(e, group, resource);
    status, _, observed, centre, _, _ = checkNavGuardDeviation(e, group, resource);
    // Scenario under test: an open band with a value above its centre
    require centre != 0 && observed > centre;
    mathint gap = observed - centre;
    assert status == HubNavDeviationSentinel.NavGuardCheckStatus.Breached <=>
        upBps(group, resource) != 0 && gap * 10000 > anchor * upBps(group, resource) && gap > minGap(group, resource);
}

/// The first value past a trip point that is not a whole number
rule upTripIsExactSatisfy(env e, address group, address resource) {
    HubNavDeviationSentinel.NavGuardCheckStatus status;
    uint256 observed;
    uint256 centre;
    mathint anchor = grownAnchor(e, group, resource);
    status, _, observed, centre, _, _ = checkNavGuardDeviation(e, group, resource);
    mathint gap = observed - centre;
    satisfy status == HubNavDeviationSentinel.NavGuardCheckStatus.Breached && centre != 0 && observed > centre
        && anchor > bandAnchorG[group][resource] && gap > 1
        && (gap - 1) * 10000 < anchor * upBps(group, resource);
}

/// A nonzero value below the centre trips exactly when the gap is over the down threshold's share of the grown anchor and
/// over the minimum gap, whenever the check returns (HubNavDeviationSentinel.sol:415)
rule downTripIsExact(env e, address group, address resource) {
    HubNavDeviationSentinel.NavGuardCheckStatus status;
    uint256 observed;
    uint256 centre;
    mathint anchor = grownAnchor(e, group, resource);
    status, _, observed, centre, _, _ = checkNavGuardDeviation(e, group, resource);
    // Scenario under test: an open band with a nonzero value below its centre
    require observed != 0 && observed < centre;
    mathint gap = centre - observed;
    assert status == HubNavDeviationSentinel.NavGuardCheckStatus.Breached <=>
        downBps(group, resource) != 0 && gap * 10000 > anchor * downBps(group, resource)
            && gap > minGap(group, resource);
}

rule downTripIsExactSatisfy(env e, address group, address resource) {
    HubNavDeviationSentinel.NavGuardCheckStatus status;
    uint256 observed;
    uint256 centre;
    mathint anchor = grownAnchor(e, group, resource);
    status, _, observed, centre, _, _ = checkNavGuardDeviation(e, group, resource);
    mathint gap = centre - observed;
    satisfy status == HubNavDeviationSentinel.NavGuardCheckStatus.Breached && observed != 0 && observed < centre
        && anchor > bandAnchorG[group][resource] && gap > 1
        && (gap - 1) * 10000 < anchor * downBps(group, resource);
}
