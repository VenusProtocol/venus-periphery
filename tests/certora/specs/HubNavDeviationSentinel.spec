import "../helpers/EBrakeOwner.spec";
import "../helpers/InitializeOnce.spec";
import "../helpers/SentinelBrakeSummary.spec";

/*
 * HubNavDeviationSentinel: who can trigger it, for which resources, when the check calls for a pause, which Hub is
 * paused, and the limits on the stored thresholds.
 *
 * EBrake calls are counted in SentinelBrakeSummary.spec. The Hub registry, the Hub and the yield group are read only
 * models that answer any value. `centre` is the drift included centre the check itself returns; its size and that of
 * the trip points are not asserted here, only what follows from them.
 */

methods {
    function EBRAKE() external returns (address) envfree;
    function HUB_REGISTRY() external returns (address) envfree;
    function trustedKeepers(address) external returns (bool) envfree;

    function _.isHub(address hub) external => hubListedG[calledContract][hub] expect bool;
    function _.hub() external => groupHubG[calledContract] expect address;
    function _.yieldGroupConfig(address group) external
        => groupConfig(calledContract, group) expect (uint256, uint16, bool, bool);
    function _.resourceConfig(address resource) external
        => resourceEntry(calledContract, resource) expect (bool, bool, address);
    function _.navGuardStatus(address resource) external
        => navStatus(calledContract, resource) expect (uint256, uint256, uint256, bool, uint256);
    function _.navGuard(address resource) external => navBand(calledContract, resource)
        expect (uint128, uint128, uint64, uint64, uint32, uint16, uint16, uint16, bool, bool);
}

use rule accessManagerChangesOnlyByOwner;
use rule accessManagerChangesOnlyByOwnerSatisfy;
use rule initializeRunsOnce;
use rule initializeRunsOnceSatisfy;
use rule keeperIsStoredAsAsked;
use rule keeperIsStoredAsAskedSatisfy;
use rule onlyTheSetterChangesKeepers;
use rule onlyTheSetterChangesKeepersSatisfy;

persistent ghost mapping(address => mapping(address => bool)) hubListedG;
persistent ghost mapping(address => address) groupHubG;
persistent ghost mapping(address => mapping(address => bool)) groupRegisteredG;
persistent ghost mapping(address => mapping(address => bool)) resourceRegisteredG;

/// Per yield group and resource: the reported value and the stored band
persistent ghost mapping(address => mapping(address => uint256)) observedG;
persistent ghost mapping(address => mapping(address => uint256)) minAllowedG;
persistent ghost mapping(address => mapping(address => uint256)) maxAllowedG;
persistent ghost mapping(address => mapping(address => uint128)) bandAnchorG;
persistent ghost mapping(address => mapping(address => uint128)) bandCentreG;
persistent ghost mapping(address => mapping(address => uint64)) bandDriftFromG;
persistent ghost mapping(address => mapping(address => uint16)) bandDriftG;
persistent ghost mapping(address => mapping(address => bool)) bandCapOnG;

function groupConfig(address hub, address group) returns (uint256, uint16, bool, bool) {
    uint256 absoluteCap;
    uint16 percentageCap;
    bool paused;
    return (absoluteCap, percentageCap, paused, groupRegisteredG[hub][group]);
}

function resourceEntry(address group, address resource) returns (bool, bool, address) {
    bool paused;
    address adapter;
    return (resourceRegisteredG[group][resource], paused, adapter);
}

function navStatus(address group, address resource) returns (uint256, uint256, uint256, bool, uint256) {
    bool clamped;
    uint256 clampedValue;
    return (
        observedG[group][resource], minAllowedG[group][resource], maxAllowedG[group][resource], clamped, clampedValue
    );
}

function navBand(address group, address resource)
    returns (uint128, uint128, uint64, uint64, uint32, uint16, uint16, uint16, bool, bool)
{
    uint64 anchoredAt;
    uint32 interval;
    uint16 upGap;
    uint16 downGap;
    bool floorOn;
    return (
        bandAnchorG[group][resource], bandCentreG[group][resource], anchoredAt, bandDriftFromG[group][resource],
        interval, bandDriftG[group][resource], upGap, downGap, bandCapOnG[group][resource], floorOn
    );
}

definition isHandler(method f) returns bool =
    f.selector == sig:handleNavGuardDeviation(address,address).selector;

definition configHub(address g, address r) returns address = currentContract.navGuardConfigs[g][r].hub;
definition pauseUp(address g, address r) returns uint16 = currentContract.navGuardConfigs[g][r].pauseUpBps;
definition pauseDown(address g, address r) returns uint16 = currentContract.navGuardConfigs[g][r].pauseDownBps;
definition isWatched(address g, address r) returns bool = currentContract.navGuardConfigs[g][r].enabled;
definition minGap(address g, address r) returns uint256 = currentContract.navGuardConfigs[g][r].minPauseGap;

/// The check's verdict, and the centre it measured from
function verdict(env e, address group, address resource) returns (bool, uint256) {
    HubNavDeviationSentinel.NavGuardCheckStatus status;
    uint256 centre;
    status, _, _, centre, _, _ = checkNavGuardDeviation(e, group, resource);
    return (status == HubNavDeviationSentinel.NavGuardCheckStatus.Breached, centre);
}

function assumeReadable(address group, address resource) {
    // Scenario under test: the pair is watched and still registered
    require isWatched(group, resource) && groupRegisteredG[configHub(group, resource)][group]
        && resourceRegisteredG[group][resource];
}

// ---------------------------------------------------------------- access

/// Every setter reverts for a caller the ACM denies (HubNavDeviationSentinel.sol:215, :248, :282). The handler is in
/// `onlyTrustedKeepersHandle`, the owner's calls in `accessManagerChangesOnlyByOwner`; `initialize` runs once
rule deniedCallerIsRejected(env e, method f, calldataarg args) filtered {
    f -> !f.isView && !isOwnerCall(f) && !isInitialize(f) && !isHandler(f)
} {
    // Scenario under test: the ACM denies the caller
    require !aclAllowedG[e.msg.sender];
    f@withrevert(e, args);
    assert lastReverted;
}

rule deniedCallerIsRejectedSatisfy(env e, method f, calldataarg args) filtered {
    f -> !f.isView && !isOwnerCall(f) && !isInitialize(f) && !isHandler(f)
} {
    f@withrevert(e, args);
    satisfy !lastReverted && aclAllowedG[e.msg.sender];
}

/// The handler reverts for anyone who is not a trusted keeper, whatever the ACM says (HubNavDeviationSentinel.sol:309)
rule onlyTrustedKeepersHandle(env e, address group, address resource) {
    bool trusted = trustedKeepers(e.msg.sender);
    handleNavGuardDeviation@withrevert(e, group, resource);
    assert !trusted => lastReverted;
}

rule onlyTrustedKeepersHandleSatisfy(env e, address group, address resource) {
    mathint calls0 = brakeCallsG;
    handleNavGuardDeviation@withrevert(e, group, resource);
    satisfy !lastReverted && !aclAllowedG[e.msg.sender] && brakeCallsG == calls0 + 1;
}

/// No function but the handler calls EBrake (HubNavDeviationSentinel.sol:330)
rule onlyTheHandlerBrakes(env e, method f, calldataarg args) {
    mathint calls0 = brakeCallsG;
    f(e, args);
    assert brakeCallsG != calls0 => isHandler(f);
}

rule onlyTheHandlerBrakesSatisfy(env e, address group, address resource) {
    mathint calls0 = brakeCallsG;
    handleNavGuardDeviation(e, group, resource);
    satisfy brakeCallsG == calls0 + 1;
}

// ---------------------------------------------------------------- what the handler does

/// The handler reverts unless the check says Breached (HubNavDeviationSentinel.sol:319 to :328)
rule handlerNeedsABreach(env e, address group, address resource) {
    bool breached;
    breached, _ = verdict(e, group, resource);
    handleNavGuardDeviation@withrevert(e, group, resource);
    assert !breached => lastReverted;
}

rule handlerNeedsABreachSatisfy(env e, address group, address resource) {
    bool breached;
    breached, _ = verdict(e, group, resource);
    handleNavGuardDeviation@withrevert(e, group, resource);
    satisfy !lastReverted && breached && observedG[group][resource] != 0;
}

/// A handled breach makes one EBrake call: the pause of the Hub stored in the config (HubNavDeviationSentinel.sol:330)
rule handlerPausesTheConfiguredHub(env e, address group, address resource) {
    address brake = EBRAKE();
    address hub = configHub(group, resource);
    mathint calls0 = brakeCallsG;
    mathint pauses0 = hubPausesG[brake][hub];
    handleNavGuardDeviation(e, group, resource);
    assert hubPausesG[brake][hub] == pauses0 + 1;
    assert brakeCallsG == calls0 + 1;
}

/// The yield group now reports to another Hub; the configured one is paused
rule handlerPausesTheConfiguredHubSatisfy(env e, address group, address resource) {
    address hub = configHub(group, resource);
    mathint pauses0 = hubPausesG[EBRAKE()][hub];
    handleNavGuardDeviation(e, group, resource);
    satisfy hub != 0 && groupHubG[group] != hub && hubPausesG[EBRAKE()][hub] == pauses0 + 1;
}

// ---------------------------------------------------------------- when the check calls for a pause

/// Only a watched pair whose Hub still lists the group, and whose group still lists the resource, can be a breach
/// (HubNavDeviationSentinel.sol:373, :377, :382)
rule breachNeedsWatchedRegisteredPair(env e, address group, address resource) {
    bool breached;
    breached, _ = verdict(e, group, resource);
    assert breached => isWatched(group, resource) && groupRegisteredG[configHub(group, resource)][group]
        && resourceRegisteredG[group][resource];
}

rule breachNeedsWatchedRegisteredPairSatisfy(env e, address group, address resource) {
    bool breached;
    uint256 centre;
    breached, centre = verdict(e, group, resource);
    satisfy breached && centre != 0 && observedG[group][resource] != 0;
}

/// A zero reading is a breach exactly when the band is open, the downside is watched and the whole centre is more
/// than `minPauseGap` (HubNavDeviationSentinel.sol:399)
rule zeroReadingDecision(env e, address group, address resource) {
    assumeReadable(group, resource);
    // Scenario under test: the value reads zero
    require observedG[group][resource] == 0;
    bool breached;
    uint256 centre;
    breached, centre = verdict(e, group, resource);
    assert breached <=> centre != 0 && pauseDown(group, resource) != 0 && centre > minGap(group, resource);
}

rule zeroReadingDecisionSatisfy(env e, address group, address resource) {
    mathint calls0 = brakeCallsG;
    handleNavGuardDeviation(e, group, resource);
    satisfy observedG[group][resource] == 0 && minGap(group, resource) != 0 && brakeCallsG == calls0 + 1;
}

/// A nonzero reading on a closed band is a breach exactly when the cap is on, the downside is watched and the reading
/// is more than `minPauseGap` (HubNavDeviationSentinel.sol:408)
rule closedBandDecision(env e, address group, address resource) {
    assumeReadable(group, resource);
    bool breached;
    uint256 centre;
    breached, centre = verdict(e, group, resource);
    // Scenario under test: the band is closed and the position still has value
    require centre == 0 && observedG[group][resource] != 0;
    assert breached <=> bandCapOnG[group][resource] && pauseDown(group, resource) != 0
        && observedG[group][resource] > minGap(group, resource);
}

rule closedBandDecisionSatisfy(env e, address group, address resource) {
    mathint calls0 = brakeCallsG;
    handleNavGuardDeviation(e, group, resource);
    satisfy bandCentreG[group][resource] == 0 && observedG[group][resource] != 0 && minGap(group, resource) != 0
        && brakeCallsG == calls0 + 1;
}

/// On an open band with a nonzero reading, a breach is always on a watched side and more than `minPauseGap` away from
/// the centre (HubNavDeviationSentinel.sol:419 to :426)
rule openBandBreachIsWatchedAndOverMinGap(env e, address group, address resource) {
    bool breached;
    uint256 centre;
    breached, centre = verdict(e, group, resource);
    uint256 observed = observedG[group][resource];
    // Scenario under test: an open band and a nonzero reading
    require centre != 0 && observed != 0;
    assert breached && observed >= centre
        => pauseUp(group, resource) != 0 && observed - centre > to_mathint(minGap(group, resource));
    assert breached && observed < centre
        => pauseDown(group, resource) != 0 && centre - observed > to_mathint(minGap(group, resource));
}

/// The reading is below the centre and only the downside is watched
rule openBandBreachIsWatchedAndOverMinGapSatisfy(env e, address group, address resource) {
    bool breached;
    uint256 centre;
    breached, centre = verdict(e, group, resource);
    satisfy breached && observedG[group][resource] != 0 && observedG[group][resource] < centre
        && pauseUp(group, resource) == 0 && minGap(group, resource) != 0;
}

// ---------------------------------------------------------------- configuration

/// Stored thresholds stay within range: up at most 10000 bps, down strictly below (HubNavDeviationSentinel.sol:252)
invariant thresholdsWithinMax(address group, address resource)
    pauseUp(group, resource) <= 10000 && pauseDown(group, resource) < 10000;

rule thresholdsWithinMaxSatisfy(env e, address group, address resource, uint16 up, uint16 down, uint256 gap) {
    requireInvariant thresholdsWithinMax(group, resource);
    setHubNavConfig(e, group, resource, up, down, gap);
    satisfy pauseUp(group, resource) == 10000 && pauseDown(group, resource) == 9999;
}

/// A pair with a threshold has a nonzero `minPauseGap`, and a watched pair has a threshold
/// (HubNavDeviationSentinel.sol:251, :256, :287)
invariant watchedPairIsFullyConfigured(address group, address resource)
    (pauseUp(group, resource) != 0 || pauseDown(group, resource) != 0 => minGap(group, resource) != 0)
        && (isWatched(group, resource) => pauseUp(group, resource) != 0 || pauseDown(group, resource) != 0);

rule watchedPairIsFullyConfiguredSatisfy(env e, address group, address resource) {
    requireInvariant watchedPairIsFullyConfigured(group, resource);
    bool watched0 = isWatched(group, resource);
    setNavMonitoringEnabled(e, group, resource, true);
    satisfy !watched0 && isWatched(group, resource) && minGap(group, resource) != 0;
}

/// Setting thresholds or starting the watch stores the Hub the yield group reports to, and only when the registry lists
/// that Hub, the Hub lists the group and the group lists the resource (HubNavDeviationSentinel.sol:449 to :453)
rule configuredHubIsVouchedFor(
    env e, bool arm, address group, address resource, uint16 up, uint16 down, uint256 gap
) {
    if (arm) {
        setNavMonitoringEnabled(e, group, resource, true);
    } else {
        setHubNavConfig(e, group, resource, up, down, gap);
    }
    address hub = configHub(group, resource);
    assert hub == groupHubG[group] && hubListedG[HUB_REGISTRY()][hub];
    assert groupRegisteredG[hub][group] && resourceRegisteredG[group][resource];
}

/// The group moved to another Hub since it was configured
rule configuredHubIsVouchedForSatisfy(env e, address group, address resource) {
    address hub0 = configHub(group, resource);
    setNavMonitoringEnabled(e, group, resource, true);
    satisfy hub0 != 0 && configHub(group, resource) != hub0 && configHub(group, resource) == groupHubG[group];
}

/// `setHubNavConfig` stores the three thresholds exactly as given and keeps the flag. `setNavMonitoringEnabled` stores
/// the flag and keeps the thresholds, and the Hub too when it disarms. The config of any pair `g`, `r` other than the
/// named one stays (HubNavDeviationSentinel.sol:261 to :264, :289, :291)
rule navConfigIsStoredAsAsked(
    env e, bool tune, address group, address resource, uint16 up, uint16 down, uint256 gap, bool enabled,
    address g, address r
) {
    address hub0 = configHub(g, r);
    uint16 up0 = pauseUp(g, r);
    uint16 down0 = pauseDown(g, r);
    uint256 gap0 = minGap(g, r);
    bool watched0 = isWatched(g, r);
    if (tune) {
        setHubNavConfig(e, group, resource, up, down, gap);
    } else {
        setNavMonitoringEnabled(e, group, resource, enabled);
    }
    bool named = g == group && r == resource;
    assert pauseUp(g, r) == (named && tune ? up : up0);
    assert pauseDown(g, r) == (named && tune ? down : down0);
    assert minGap(g, r) == (named && tune ? gap : gap0);
    assert isWatched(g, r) == (named && !tune ? enabled : watched0);
    // The Hub stored by the other two cases is in `configuredHubIsVouchedFor`
    assert !named || (!tune && !enabled) => configHub(g, r) == hub0;
}

/// A watched pair gets new thresholds, stays watched, and keeps them when it is disarmed
rule navConfigIsStoredAsAskedSatisfy(
    env e, address group, address resource, uint16 up, uint16 down, uint256 gap
) {
    uint16 up0 = pauseUp(group, resource);
    setHubNavConfig(e, group, resource, up, down, gap);
    bool watched1 = isWatched(group, resource);
    setNavMonitoringEnabled(e, group, resource, false);
    satisfy watched1 && !isWatched(group, resource) && up != up0 && down != 0 && pauseUp(group, resource) == up
        && pauseDown(group, resource) == down && minGap(group, resource) == gap && configHub(group, resource) != 0;
}

/// No function but the two setters changes a pair's config. View functions are filtered: they change nothing
rule onlyTheSettersChangeNavConfigs(
    env e, method f, calldataarg args, address group, address resource
) filtered { f -> !f.isView } {
    address hub0 = configHub(group, resource);
    uint16 up0 = pauseUp(group, resource);
    uint16 down0 = pauseDown(group, resource);
    uint256 gap0 = minGap(group, resource);
    bool watched0 = isWatched(group, resource);
    f(e, args);
    assert configHub(group, resource) != hub0 || pauseUp(group, resource) != up0
        || pauseDown(group, resource) != down0 || minGap(group, resource) != gap0
        || isWatched(group, resource) != watched0
        => f.selector == sig:setHubNavConfig(address,address,uint16,uint16,uint256).selector
            || f.selector == sig:setNavMonitoringEnabled(address,address,bool).selector;
}

rule onlyTheSettersChangeNavConfigsSatisfy(
    env e, address group, address resource, uint16 up, uint16 down, uint256 gap
) {
    address hub0 = configHub(group, resource);
    uint16 up0 = pauseUp(group, resource);
    setHubNavConfig(e, group, resource, up, down, gap);
    satisfy hub0 != 0 && configHub(group, resource) != hub0 && pauseUp(group, resource) != up0;
}
