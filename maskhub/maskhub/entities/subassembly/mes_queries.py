from maskhub.mes.queries import execute_mes_query


def get_subassembly_items_to_update() -> dict:
    query = """
            SELECT DISTINCT
              C.ContainerID as container_id,
              C.ContainerName AS container_name,
              pb.ProductName AS product_name,
              wb.WorkflowBaseId AS workflow_base_id,
              wb.WorkflowName as workflow_name,
              E.BOMName AS bom_name,
              C.LastActivityDate AS mes_last_changed_date,
              A.MfgOrderName AS mfg_order_name
            FROM Container C
            INNER JOIN cammes.CurrentStatus cs ON cs.CurrentStatusId =  C.CurrentStatusId
            LEFT JOIN MfgOrder A ON A.MfgOrderId = C.MfgOrderId
            LEFT JOIN OrderStatus B ON B.OrderStatusId = A.OrderStatusId
            LEFT JOIN BOM D ON D.BOMId = C.BOMId
            LEFT JOIN BOMBase E ON E.BOMBaseId = D.BOMBaseId
            LEFT JOIN cammes.Product p on p.ProductId=c.ProductId
            LEFT JOIN cammes.ProductBase pb on pb.ProductBaseId=p.ProductBaseId
            LEFT JOIN cammes.WorkflowStep WS on WS.WorkflowStepId=cs.WorkflowStepId
            LEFT JOIN cammes.workflow w on w.WorkflowId= ws.WorkflowId
            LEFT JOIN cammes.WorkflowBase WB on WB.WorkflowBaseId=w.WorkflowBaseId
            WHERE C.LastActivityDate BETWEEN DATEADD(day, -7, GETDATE()) AND GETDATE()
              AND C.ContainerName NOT LIKE 'SA-X%'
              AND (C.ContainerName LIKE 'BR-%' OR C.ContainerName LIKE 'SA-%')
              AND A.MfgOrderName IS NOT NULL
              AND A.MfgOrderName NOT LIKE 'X-SAR%'
            """
    return execute_mes_query(query)


def get_current_workflow_steps(container_names: list[str], mfg_order_names: list[str] = None) -> dict:
    if not container_names:
        return {}
    query = """
            SELECT
              C.ContainerName as 'Subassembly',
              wb.WorkflowName as 'Current Workflow',
              CASE WHEN HR.HoldReasonName IS NOT NULL THEN 'On-Hold'
                   ELSE ws.WorkflowStepName
              END AS 'Current Workflow Step',
              HR.HoldReasonName as 'Hold Reason',
              CASE C.Status
                WHEN 1 THEN 'Active'
                WHEN 2 THEN 'Closed'
                WHEN 3 THEN 'Shipped'
                WHEN 4 THEN 'Issued'
                ELSE CONCAT( 'Undefined Value = ', C.Status)
              END AS Status
            """
    join_query = """
                 FROM cammes.Container C
                 JOIN cammes.CurrentStatus cs on cs.CurrentStatusId = c.CurrentStatusId
                 JOIN cammes.WorkflowStep WS on WS.WorkflowStepId=cs.WorkflowStepId
                 JOIN cammes.workflow w on w.WorkflowId= ws.WorkflowId
                 JOIN cammes.WorkflowBase WB on WB.WorkflowBaseId=w.WorkflowBaseId
                 LEFT JOIN cammes.HoldReason HR on HR.HoldReasonId=c.HoldReasonId
                """
    if mfg_order_names:
        query += """
                 , MO.MfgOrderName AS 'id',
                 CASE
                   WHEN OS.OrderStatusName = 'Completed' THEN 'Completed'
                   WHEN OS.OrderStatusName = 'Released' THEN 'In Progress'
                   ELSE OS.OrderStatusName
                 END AS 'status',
                 MO.ReleaseDate as 'approved_date',
                 CASE
                   WHEN OS.OrderStatusName = 'Released' AND MO.psiCompleteDate != '' THEN NULL
                   WHEN OS.OrderStatusName = 'Completed' THEN MO.psiCompletedDate
                 END AS 'completed_date'
                 """
        query += join_query
        query += """
                 JOIN MfgOrder MO on MO.MfgOrderId = C.MfgOrderId
                 LEFT JOIN cammes.OrderStatus OS ON OS.OrderStatusId=MO.OrderStatusId
                 WHERE mo.MfgOrderName LIKE '%SAR-%' AND C.ContainerName IN %s AND MO.MfgOrderName IN %s
                 """
        return execute_mes_query(
            query,
            (
                tuple(container_names),
                tuple(mfg_order_names),
            ),
        )
    else:
        query += join_query
        query += """
                 WHERE C.ContainerName IN %s
                 """
        return execute_mes_query(query, (tuple(container_names),))


def get_current_subassembly_wip(container_names: list[str]) -> dict:
    query = """
            SELECT
              C.ContainerName AS Container,
              WFB.WorkflowName AS Workflow_Name,
              CASE
                WHEN (
                  WFB.WorkflowName LIKE 'PSIQ-SA-Test%'
                  OR WFB.WorkflowName LIKE 'SA-Standard-Test%'
                  OR WFB.WorkflowName = 'SA-Verification-Flow'
                )
                THEN 'Subassembly Test'
                WHEN (WFB.WorkflowName LIKE 'PSIFAU-%' OR WFB.WorkflowName = 'psiFAUsC2C-Engg-Flow')
                THEN 'PSIFAU Build'
                WHEN WFB.WorkflowName LIKE 'C2C-Build-Flow%' OR WFB.WorkflowName LIKE 'F2C-Build-Flow'
                THEN 'Edge Coupling'
                WHEN WFB.WorkflowName LIKE 'PSIQ-SA%' OR WFB.WorkflowName LIKE 'SA-%'
                THEN 'Subassembly Build'
                ELSE 'None'
              END AS Workflow_Group,
              WFS.WorkflowStepName AS Workflow_Step,
              L.LocationName AS Current_Location,
              C.FactoryStartDate AS StartTime,
              (
                SELECT MAX(HM.txndate)
                FROM Cammes.Historymainline HM
                INNER JOIN Cammes.Moveinhistory MIH  ON MIH.HistoryMainlineId = HM.HistoryMainlineId
                WHERE HM.TxnserviceName = 'MoveIn'  AND HM.ContainerId = C.ContainerId   AND HM.WorkflowStepId = CS.WorkflowStepId
              ) AS Move_In_Time,
            /* Move_Out_Time (Latest MoveStd) */
              (
                SELECT MAX(HM1.txndate)
                FROM Cammes.Historymainline HM1
                INNER JOIN Cammes.Movehistory MH ON MH.HistoryMainlineId = HM1.HistoryMainlineId
                WHERE (HM1.TxnserviceName = 'MoveStd' OR HM1.TxnserviceName = 'MoveNonStd')
                  AND HM1.ContainerId = C.ContainerId
                  AND HM1.WorkflowStepId = CS.WorkflowStepId
              ) AS Move_Out_Time,
              C.psiMaterialCompletedDate AS Completed_Date,
              IIF(C.psiMaterialCompletedDate IS NOT NULL, 1, 0) AS build_completed
            FROM Cammes.Container C
            LEFT JOIN Cammes.CurrentStatus CS  ON CS.CurrentStatusId = C.CurrentStatusId
            LEFT JOIN Cammes.Workflowstep WFS  ON WFS.WorkflowStepId = CS.WorkflowStepId
            LEFT JOIN Cammes.Workflow WF ON WF.WorkflowId = WFS.WorkflowId
            LEFT JOIN Cammes.Workflowbase WFB  ON WFB.WorkflowBaseId = WF.WorkflowBaseId
            LEFT JOIN Cammes.Product P ON P.ProductId = C.ProductId
            LEFT JOIN Cammes.ProductBase PB  ON PB.ProductBaseId = P.ProductBaseId
            LEFT JOIN Cammes.Producttype PT  ON PT.ProductTypeId = P.ProductTypeId
            LEFT JOIN cammes.Location L  ON CS.LocationId = L.LocationId
            WHERE C.ContainerName IN %s
            """
    return execute_mes_query(query, (tuple(container_names),))


def get_historical_subassembly_transactions(container_names: list[str]) -> dict:
    query = """
            SELECT DISTINCT
              C.ContainerName AS Container,
              WFB.WorkflowName AS Workflow_Name,
              CASE
                WHEN (
                  WFB.WorkflowName LIKE 'PSIQ-SA-Test%'
                  OR WFB.WorkflowName LIKE 'SA-Standard-Test%'
                  OR WFB.WorkflowName = 'SA-Verification-Flow'
                )
                THEN 'Subassembly Test'
                WHEN (WFB.WorkflowName LIKE 'PSIFAU-%' OR WFB.WorkflowName = 'psiFAUsC2C-Engg-Flow')
                THEN 'PSIFAU Build'
                WHEN WFB.WorkflowName LIKE 'C2C-Build-Flow%' OR WFB.WorkflowName LIKE 'F2C-Build-Flow'
                THEN 'Edge Coupling'
                WHEN WFB.WorkflowName LIKE 'PSIQ-SA%' OR WFB.WorkflowName LIKE 'SA-%'
                THEN 'Subassembly Build'
                ELSE 'None'
              END AS Workflow_Group,
              WFS.WorkflowStepName AS Workflow_Step,
              L.LocationName AS Current_Location,
              C.FactoryStartDate AS StartTime,
              C.psiMaterialCompletedDate AS Completed_Date,
              /* Move_In_Time  */
              (
                  SELECT MAX(HM1.txndate)
                  FROM Cammes.Historymainline HM1
                  INNER JOIN Cammes.Moveinhistory MIH
                      ON MIH.HistoryMainlineId = HM1.HistoryMainlineId
                  WHERE HM1.TxnserviceName = 'MoveIn'
                    AND HM1.ContainerId = C.ContainerId
                    AND HM1.WorkflowStepId = HM.WorkflowStepId
              ) AS Move_In_Time,
              /* Move_Out_Time  */
              (
                  SELECT MAX(HM2.txndate)
                  FROM Cammes.Historymainline HM2
                  INNER JOIN Cammes.Movehistory MH
                      ON MH.HistoryMainlineId = HM2.HistoryMainlineId
                  WHERE (HM2.TxnserviceName = 'MoveStd' OR HM2.TxnserviceName = 'MoveNonStd')
                    AND HM2.ContainerId = C.ContainerId
                    AND HM2.WorkflowStepId = HM.WorkflowStepId
              ) AS Move_Out_Time
            FROM Cammes.Container C
            INNER JOIN Cammes.Historymainline HM
                ON HM.ContainerId = C.ContainerId
            INNER JOIN Cammes.Workflowstep WFS
                ON WFS.WorkflowStepId = HM.WorkflowStepId
            INNER JOIN Cammes.Workflow WF
                ON WF.WorkflowId = WFS.WorkflowId
            INNER JOIN Cammes.Workflowbase WFB
                ON WFB.WorkflowBaseId = WF.WorkflowBaseId
            LEFT JOIN Cammes.Product P
                ON P.ProductId = C.ProductId
            LEFT JOIN Cammes.ProductBase PB
                ON PB.ProductBaseId = P.ProductBaseId
            LEFT JOIN Cammes.Producttype PT
                ON PT.ProductTypeId = P.ProductTypeId
              LEFT JOIN Cammes.CurrentStatus CS ON CS.CurrentStatusId = C.CurrentStatusId
            LEFT JOIN Cammes.Location L
                ON CS.LocationId = L.LocationId
              LEFT JOIN Cammes.Employee E on E.EmployeeId=HM.EmployeeId
            WHERE C.ContainerName IN %s
            """
    return execute_mes_query(query, (tuple(container_names),))


def get_subassemblies_and_chips_in_hierarchy(container_name: str) -> dict:
    query = """
            WITH ContainerNames AS (
              SELECT
                c1.ContainerName AS Container_name,
                c2.ContainerName AS Container_name_2,
                c2.psiChipName As psiChipName,
                HM.TxnDate as issued_time
              FROM Cammes.HistoryMainline HM
              INNER JOIN Cammes.Container C1 ON C1.ContainerId = hm.HistoryId
              INNER JOIN Cammes.ComponentIssueHistory CH ON CH.HISTORYMAINLINEID = HM.HISTORYMAINLINEID
              INNER JOIN Cammes.IssueHistoryDetail IHD ON IHD.COMPONENTISSUEHISTORYID = CH.COMPONENTISSUEHISTORYID
              INNER JOIN Cammes.IssueActualsHistory IAH ON IAH.ISSUEHISTORYDETAILID = IHD.ISSUEHISTORYDETAILID
              INNER JOIN Cammes.Container C2 ON C2.ContainerId = IAH.FROMCONTAINERID
              INNER JOIN Cammes.WorkflowStep WS ON WS.WorkflowStepId = HM.WorkflowStepId
              WHERE HM.TxnServiceName = 'ComponentIssue'
                AND c1.ContainerName = %s
            ),
            MAIN AS (
              SELECT
                c1.ContainerName AS container_name,
                c2.ContainerName AS chip_serial_number,
                SA.ContainerName subassembly,
                HM.TxnDate as issued_time
              FROM
                Cammes.HistoryMainline HM
              INNER JOIN Cammes.Container C1 ON C1.ContainerId = hm.HistoryId
              INNER JOIN Cammes.ComponentIssueHistory CH ON CH.HISTORYMAINLINEID = HM.HISTORYMAINLINEID
              INNER JOIN Cammes.IssueHistoryDetail IHD ON IHD.COMPONENTISSUEHISTORYID = CH.COMPONENTISSUEHISTORYID
              INNER JOIN Cammes.IssueActualsHistory IAH ON IAH.ISSUEHISTORYDETAILID = IHD.ISSUEHISTORYDETAILID
              INNER JOIN Cammes.Container C2 ON C2.ContainerId = IAH.FROMCONTAINERID AND C2.ContainerName NOT LIKE '%SA%'
              INNER JOIN Cammes.WorkflowStep WS ON WS.WorkflowStepId = HM.WorkflowStepId
              LEFT JOIN (
                SELECT
                  c2.ContainerName,
                  IHD.COMPONENTISSUEHISTORYID
                FROM
                  Cammes.HistoryMainline HM
                INNER JOIN Cammes.Container C1 ON C1.ContainerId = hm.HistoryId
                INNER JOIN Cammes.ComponentIssueHistory CH ON CH.HISTORYMAINLINEID = HM.HISTORYMAINLINEID
                INNER JOIN Cammes.IssueHistoryDetail IHD ON IHD.COMPONENTISSUEHISTORYID = CH.COMPONENTISSUEHISTORYID
                INNER JOIN Cammes.IssueActualsHistory IAH ON IAH.ISSUEHISTORYDETAILID = IHD.ISSUEHISTORYDETAILID
                INNER JOIN Cammes.Container C2 ON C2.ContainerId = IAH.FROMCONTAINERID AND C2.ContainerName LIKE '%SA%'
                WHERE HM.TxnServiceName = 'ComponentIssue'
                  AND c1.ContainerName IN (
                                            SELECT DISTINCT
                                              ISNULL(Container_name, 'Container_list')
                                            FROM
                                              ContainerNames
                                            UNION
                                            SELECT DISTINCT
                                              ISNULL(Container_name_2, 'Container_list')
                                            FROM
                                              ContainerNames
                                          )
              ) SA ON SA.ComponentIssueHistoryId = IHD.COMPONENTISSUEHISTORYID
              WHERE HM.TxnServiceName = 'ComponentIssue'
                AND c1.ContainerName IN (
                                          SELECT DISTINCT
                                            ISNULL(Container_name, 'Container_list')
                                          FROM
                                            ContainerNames
                                          UNION
                                          SELECT DISTINCT
                                            ISNULL(Container_name_2, 'Container_list')
                                          FROM
                                            ContainerNames
                                        )
            )
            SELECT * FROM MAIN
            """
    return execute_mes_query(query, container_name)
