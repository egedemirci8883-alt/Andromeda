module priority_arbiter (
    input  wire        clk,
    input  wire        rst,
    input  wire        valid_in,
    input  wire [3:0]  ch_valid,
    input  wire [15:0] score0,
    input  wire [15:0] score1,
    input  wire [15:0] score2,
    input  wire [15:0] score3,
    output reg         valid_out,
    output reg         any_valid,
    output reg  [1:0]  best_id,
    output reg  [15:0] best_score
);

    reg        comb_any;
    reg [1:0]  comb_id;
    reg [15:0] comb_score;

    always @* begin
        comb_any   = 1'b0;
        comb_id    = 2'd0;
        comb_score = 16'd0;

        if (ch_valid[0]) begin
            comb_any   = 1'b1;
            comb_id    = 2'd0;
            comb_score = score0;
        end

        if (ch_valid[1] && (!comb_any || (score1 > comb_score))) begin
            comb_any   = 1'b1;
            comb_id    = 2'd1;
            comb_score = score1;
        end

        if (ch_valid[2] && (!comb_any || (score2 > comb_score))) begin
            comb_any   = 1'b1;
            comb_id    = 2'd2;
            comb_score = score2;
        end

        if (ch_valid[3] && (!comb_any || (score3 > comb_score))) begin
            comb_any   = 1'b1;
            comb_id    = 2'd3;
            comb_score = score3;
        end
    end

    always @(posedge clk) begin
        if (rst) begin
            valid_out  <= 1'b0;
            any_valid  <= 1'b0;
            best_id    <= 2'd0;
            best_score <= 16'd0;
        end else begin
            valid_out  <= valid_in;
            any_valid  <= comb_any;
            best_id    <= comb_id;
            best_score <= comb_score;
        end
    end

endmodule
