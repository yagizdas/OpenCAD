# Desktop and Windows acceptance checks

Use a disposable local folder and test drawings. Record the OS, client, CAD version, connection mode, and any security policy that prevented installation. The local automated suite does not establish that a specific office machine supports the live connections.

## First Windows pilot

1. Copy only `CADAIF-Windows.exe` to a Windows test account. Start with Claude Desktop signed in, internet available and no development tools installed. Check the controls at your usual display scaling. Choose **Türkçe** or **English**, then **Set up with Claude**.
2. Approve the extension in Claude Desktop. If nothing opens, use **Show install steps → Copy extension file path** and follow the instructions in the window. Check that the guide waits for actual discovery of 12 tools. Start a new chat if necessary.
3. Check that the green tick appears. Ask Claude for an Excel takeoff of sample_villa_plan.dxf. Verify that `Takeoffs` in the project folder has a newly generated workbook in the chosen language. Compare it with sample_takeoff.xlsx. Expect four rooms and 83.60 m². This first check needs no AutoCAD.
4. Reopen the app and check it remembers the project. Choose a test PDF or DXF from outside the project. Check the working copy under `Drawings`, paste the request into Claude and confirm the original file stays unchanged. Confirm that the folder in `cad_status` matches **Project folder**.
5. For LT only, close AutoCAD and open **Setup help → AutoCAD LT**. Add the plug-in, reopen LT and test the worker as described below. Keep office security controls enabled.

## Full pack and native integrations

Use a separate test account or remove the pilot extension in Claude Desktop before trying the manual installation.

1. Extract the entire ZIP. Run Setup. Choose Turkish, then verify the generated dashboard, workbook headers, hidden project config and skill. A second setup should preserve the first workspace.
2. Install the unsigned MCPB if the workspace permits it. Select the disposable folder. Open the same project in Claude Code separately. Verify 12 tools, four starter prompts, the expected folder and language in each client. Ask for the sample floor plan PNG and 83.60 m² workbook.
3. Save a copy and reopen it. Draw a test line, preview the image and confirm a backup exists. Undo, redo and restore the checkpoint. Reopen the result in CAD. Test rejection of a path outside the folder.
4. On Windows, open a saved model-space drawing in each supported COM product. Ensure the filename in cad_status matches. Inspect and render using live mode. Add a circle in a structured live batch. Check it in the application, verify the backup and undo the group. Confirm a different drawing path is refused.
5. On AutoCAD LT 2024+ load the optional worker and type INSAAT in a clean saved drawing. With lisp_ipc selected, use a single numeric circle command. Verify a single new circle, press Esc, check Undo and verify the backup. Confirm that a stopped worker reports unavailable.
6. Close the drawing. Select accore on a Core Console installation. Repeat the test on a DWG copy. Reopen the DWG to verify the change. With ODA installed separately, convert another copy to DXF and back. Compare known lengths, layer counts, attributes and the original. Check specialist object preservation separately.
7. Confirm no office user needs to lower CAD security settings. A blocked or unsigned installation needs review by the office administrator.
