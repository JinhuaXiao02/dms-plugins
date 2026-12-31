import QtQuick
import QtTest
import "../../displayOutput/js/Profile.js" as Profile

TestCase {
    name: "NiriFlowDisplayProfile"
    function test_enableStep() {
        verify(Profile.stepsEnable([{exec:["output", "A", "on"]}], "A"))
        verify(!Profile.stepsEnable([{exec:["output", "B", "on"]}], "A"))
    }
    function test_layout() {
        let outputs = {A: {mode:"1920x1080",scale:2}, B: {mode:"1280x720"}}
        const monitors = [{name:"A"}, {name:"B"}]
        Profile.placeInProfile(outputs, ["B"], m => m.name, monitors, null)
        compare(outputs.B.position.x, 960)
        Profile.placeInProfile(outputs, ["B"], m => m.name, monitors, {A:{x:0,y:9}, B:{x:-400,y:10}})
        compare(outputs.A.position.x, 400)
        compare(outputs.B.position.y, 1)
    }
}
